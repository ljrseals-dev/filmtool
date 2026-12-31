"""Durable, local-first media job queue backed by SQLite.

The queue stores data-only job payloads. It never executes shell commands or
imports handler names supplied by clients. Workers dispatch only through an
explicit in-process registry.
"""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_JOB_TYPE = re.compile(r"^[a-z][a-z0-9_.-]{1,95}$")
_OWNER = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
_MAX_PAYLOAD_BYTES = 1_048_576


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _json(value: Any) -> str:
    try:
        encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("job data must be finite JSON-compatible values") from exc
    if len(encoded.encode("utf-8")) > _MAX_PAYLOAD_BYTES:
        raise ValueError("job payload exceeds 1 MiB")
    return encoded


class JobQueue:
    """Thread/process-safe queue; SQLite serializes claims with BEGIN IMMEDIATE."""

    def __init__(self, database: str | Path, *, lease_seconds: int = 120) -> None:
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 5 <= lease_seconds <= 86400:
            raise ValueError("lease_seconds must be an integer between 5 and 86400")
        raw = Path(database).expanduser()
        if raw.is_symlink():
            raise ValueError("job database must not be a symlink")
        raw.parent.mkdir(parents=True, exist_ok=True)
        self.database = raw.resolve()
        self.lease_seconds = lease_seconds
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database, timeout=15, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=15000")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    job_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('queued','running','succeeded','failed','cancelled')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL,
                    lease_owner TEXT,
                    lease_expires_at TEXT,
                    idempotency_key TEXT UNIQUE,
                    result_json TEXT,
                    error_code TEXT,
                    error_message TEXT,
                    cancel_requested INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS jobs_claim_idx ON jobs(status, created_at);
                CREATE INDEX IF NOT EXISTS jobs_lease_idx ON jobs(status, lease_expires_at);
                CREATE TABLE IF NOT EXISTS job_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                    occurred_at TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    detail_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS job_events_job_idx ON job_events(job_id, sequence);
            """)

    def _event(self, db: sqlite3.Connection, job_id: str, event: str, detail: Any = None) -> None:
        db.execute(
            "INSERT INTO job_events(job_id, occurred_at, event_type, detail_json) VALUES(?,?,?,?)",
            (job_id, _now(), event, _json(detail or {})),
        )

    @staticmethod
    def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        value = dict(row)
        value["payload"] = json.loads(value.pop("payload_json"))
        value["result"] = json.loads(value.pop("result_json")) if value["result_json"] else None
        value.pop("result_json")
        value["cancel_requested"] = bool(value["cancel_requested"])
        return value

    def submit(
        self,
        job_type: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str | None = None,
        max_attempts: int = 3,
    ) -> dict[str, Any]:
        if not isinstance(job_type, str) or not _JOB_TYPE.fullmatch(job_type):
            raise ValueError("job_type must be a lowercase dotted identifier")
        if not isinstance(payload, dict):
            raise ValueError("payload must be a JSON object")
        payload_json = _json(payload)
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 20:
            raise ValueError("max_attempts must be an integer between 1 and 20")
        if idempotency_key is not None and (
            not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 200
        ):
            raise ValueError("idempotency_key must contain 1..200 characters")
        now, job_id = _now(), str(uuid.uuid4())
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if idempotency_key:
                existing = db.execute("SELECT * FROM jobs WHERE idempotency_key=?", (idempotency_key,)).fetchone()
                if existing:
                    if existing["job_type"] != job_type or existing["payload_json"] != payload_json:
                        db.rollback()
                        raise ValueError("idempotency key already belongs to a different request")
                    db.commit()
                    return self._row(existing)  # type: ignore[return-value]
            db.execute(
                """INSERT INTO jobs(id,job_type,payload_json,status,created_at,updated_at,max_attempts,idempotency_key)
                   VALUES(?,?,?,'queued',?,?,?,?)""",
                (job_id, job_type, payload_json, now, now, max_attempts, idempotency_key),
            )
            self._event(db, job_id, "queued", {"job_type": job_type})
            row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            db.commit()
            return self._row(row)  # type: ignore[return-value]

    def _recover_expired(self, db: sqlite3.Connection, now: str) -> None:
        expired = db.execute(
            "SELECT id,attempts,max_attempts,cancel_requested FROM jobs WHERE status='running' AND lease_expires_at < ?",
            (now,),
        ).fetchall()
        for row in expired:
            status = "cancelled" if row["cancel_requested"] else ("failed" if row["attempts"] >= row["max_attempts"] else "queued")
            db.execute(
                """UPDATE jobs SET status=?, lease_owner=NULL, lease_expires_at=NULL, updated_at=?,
                   error_code='worker_lease_expired', error_message='Worker lease expired'
                   WHERE id=? AND status='running'""",
                (status, now, row["id"]),
            )
            self._event(db, row["id"], "lease_expired", {"next_status": status})

    def claim(self, worker_id: str) -> dict[str, Any] | None:
        if not isinstance(worker_id, str) or not _OWNER.fullmatch(worker_id):
            raise ValueError("worker_id contains unsupported characters")
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="milliseconds")
        expires = (now_dt + timedelta(seconds=self.lease_seconds)).isoformat(timespec="milliseconds")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._recover_expired(db, now)
            row = db.execute(
                "SELECT * FROM jobs WHERE status='queued' ORDER BY created_at,id LIMIT 1"
            ).fetchone()
            if row is None:
                db.commit()
                return None
            db.execute(
                """UPDATE jobs SET status='running', attempts=attempts+1, lease_owner=?,
                   lease_expires_at=?, updated_at=?, error_code=NULL, error_message=NULL WHERE id=?""",
                (worker_id, expires, now, row["id"]),
            )
            self._event(db, row["id"], "claimed", {"worker_id": worker_id, "attempt": row["attempts"] + 1})
            claimed = db.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone()
            db.commit()
            return self._row(claimed)

    def heartbeat(self, job_id: str, worker_id: str) -> bool:
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat(timespec="milliseconds")
        expires = (now_dt + timedelta(seconds=self.lease_seconds)).isoformat(timespec="milliseconds")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute(
                """UPDATE jobs SET lease_expires_at=?,updated_at=? WHERE id=? AND status='running'
                   AND lease_owner=? AND cancel_requested=0""",
                (expires, now, job_id, worker_id),
            )
            db.commit()
            return result.rowcount == 1

    def is_cancel_requested(self, job_id: str, worker_id: str) -> bool:
        with self._connect() as db:
            row = db.execute("SELECT cancel_requested,lease_owner,status FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None or row["lease_owner"] != worker_id or row["status"] != "running":
            return True
        return bool(row["cancel_requested"])

    def complete(self, job_id: str, worker_id: str, result: Any) -> bool:
        result_json = _json(result)
        now = _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT cancel_requested FROM jobs WHERE id=? AND status='running' AND lease_owner=?",
                             (job_id, worker_id)).fetchone()
            if row is None:
                db.rollback()
                return False
            status = "cancelled" if row["cancel_requested"] else "succeeded"
            db.execute(
                """UPDATE jobs SET status=?,result_json=?,updated_at=?,lease_owner=NULL,lease_expires_at=NULL
                   WHERE id=?""",
                (status, result_json, now, job_id),
            )
            self._event(db, job_id, status, {"worker_id": worker_id})
            db.commit()
            return True

    def fail(self, job_id: str, worker_id: str, error_code: str, message: str) -> bool:
        code = re.sub(r"[^a-z0-9_.-]", "_", str(error_code).lower())[:80] or "worker_error"
        safe_message = str(message).replace("\x00", "")[:1000]
        now = _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT attempts,max_attempts,cancel_requested FROM jobs WHERE id=? AND status='running' AND lease_owner=?",
                (job_id, worker_id),
            ).fetchone()
            if row is None:
                db.rollback()
                return False
            status = "cancelled" if row["cancel_requested"] else (
                "queued" if row["attempts"] < row["max_attempts"] else "failed"
            )
            db.execute(
                """UPDATE jobs SET status=?,updated_at=?,lease_owner=NULL,lease_expires_at=NULL,
                   error_code=?,error_message=? WHERE id=?""",
                (status, now, code, safe_message, job_id),
            )
            self._event(db, job_id, "attempt_failed", {"worker_id": worker_id, "next_status": status, "error_code": code})
            db.commit()
            return True

    def cancel(self, job_id: str) -> dict[str, Any] | None:
        now = _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                db.rollback()
                return None
            if row["status"] == "queued":
                db.execute("UPDATE jobs SET status='cancelled',updated_at=? WHERE id=?", (now, job_id))
                self._event(db, job_id, "cancelled")
            elif row["status"] == "running":
                db.execute("UPDATE jobs SET cancel_requested=1,updated_at=? WHERE id=?", (now, job_id))
                self._event(db, job_id, "cancel_requested")
            result = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            db.commit()
            return self._row(result)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            return self._row(db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())

    def events(self, job_id: str) -> list[dict[str, Any]] | None:
        with self._connect() as db:
            if db.execute("SELECT 1 FROM jobs WHERE id=?", (job_id,)).fetchone() is None:
                return None
            rows = db.execute(
                "SELECT sequence,occurred_at,event_type,detail_json FROM job_events WHERE job_id=? ORDER BY sequence",
                (job_id,),
            ).fetchall()
        return [{"sequence": r["sequence"], "occurred_at": r["occurred_at"],
                 "event_type": r["event_type"], "detail": json.loads(r["detail_json"])} for r in rows]
