"""Append-only, hash-chained provenance events for Filmtool projects.

A checksum establishes byte identity, not authenticity or truth. This ledger is
an integrity-evident local history, not a digital signature or trusted timestamp.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

GENESIS = "0" * 64


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _event_hash(event: dict[str, Any]) -> str:
    payload = {key: value for key, value in event.items() if key != "event_hash"}
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _ledger_path(project_root: str | Path, *, create: bool = False) -> Path:
    root = Path(project_root).expanduser().resolve()
    if not root.is_dir():
        raise ValueError("project root must exist and be a directory")
    metadata = root / ".filmtool"
    if metadata.is_symlink():
        raise ValueError("provenance directory must not be a symlink")
    if create:
        metadata.mkdir(parents=True, exist_ok=True)
    if metadata.exists() and not metadata.is_dir():
        raise ValueError("provenance metadata path is not a directory")
    if metadata.resolve().parent != root:
        raise ValueError("provenance directory escapes project root")
    ledger = metadata / "provenance.jsonl"
    if ledger.is_symlink():
        raise ValueError("provenance ledger must not be a symlink")
    return ledger


def read_events(project_root: str | Path) -> list[dict[str, Any]]:
    """Read ledger events; malformed lines are rejected, never skipped."""
    path = _ledger_path(project_root)
    if not path.exists():
        return []
    events: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                raise ValueError(f"blank provenance record at line {line_number}")
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid provenance JSON at line {line_number}") from exc
            if not isinstance(event, dict):
                raise ValueError(f"provenance record {line_number} is not an object")
            events.append(event)
    return events


def verify_ledger(project_root: str | Path) -> dict[str, Any]:
    """Verify event hashes and previous-event links without asserting truth."""
    try:
        events = read_events(project_root)
    except (OSError, ValueError) as exc:
        return {"status": "INSUFFICIENT_EVIDENCE", "verified_events": 0, "error": str(exc)}
    previous = GENESIS
    for index, event in enumerate(events, 1):
        if event.get("sequence") != index or event.get("previous_event_hash") != previous:
            return {"status": "INSUFFICIENT_EVIDENCE", "verified_events": index - 1, "error": f"sequence or chain link mismatch at event {index}"}
        actual = _event_hash(event)
        if event.get("event_hash") != actual:
            return {"status": "INSUFFICIENT_EVIDENCE", "verified_events": index - 1, "error": f"event hash mismatch at event {index}"}
        previous = actual
    return {
        "status": "integrity_chain_valid",
        "verified_events": len(events),
        "last_event_hash": previous,
        "integrity_note": "A valid hash chain does not establish authorship, trusted time, or factual truth.",
    }


def append_event(project_root: str | Path, event_type: str, *, artifact_id: str,
                 source_sha256: str | None = None, output_sha256: str | None = None,
                 details: dict[str, Any] | None = None) -> dict[str, Any]:
    """Append one canonical event. Existing ledger records are never rewritten."""
    if not event_type or not event_type.strip():
        raise ValueError("event_type must be non-empty")
    for label, digest in (("source_sha256", source_sha256), ("output_sha256", output_sha256)):
        if digest is not None and (len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest.lower())):
            raise ValueError(f"{label} must be a 64-character SHA-256 hex digest")
    path = _ledger_path(project_root, create=True)
    verification = verify_ledger(project_root)
    if verification["status"] == "INSUFFICIENT_EVIDENCE":
        raise ValueError(f"refusing to extend invalid provenance ledger: {verification['error']}")
    previous = verification.get("last_event_hash", GENESIS)
    event: dict[str, Any] = {
        "schema_version": 1,
        "sequence": verification["verified_events"] + 1,
        "event_id": str(uuid4()),
        "event_type": event_type,
        "artifact_id": artifact_id,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "source_sha256": source_sha256,
        "output_sha256": output_sha256,
        "details": details or {},
        "previous_event_hash": previous,
    }
    event["event_hash"] = _event_hash(event)
    encoded = _canonical(event) + b"\n"
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "ab", closefd=False) as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    return event
