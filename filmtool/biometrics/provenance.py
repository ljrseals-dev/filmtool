"""Versioned canonical hash-chain evidence ledger; integrity is not authenticity."""
from __future__ import annotations

import hashlib
import json
import os
from enum import Enum
from pathlib import Path
from typing import Any
from uuid import uuid4

GENESIS = "0" * 64


class IntegrityStatus(str, Enum):
    VALID = "VALID"
    INVALID = "INVALID"
    INCOMPLETE = "INCOMPLETE"
    UNVERIFIED = "UNVERIFIED"


def canonical_json(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def record_hash(record: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json({k: v for k, v in record.items() if k != "record_hash"})).hexdigest()


class EvidenceLedger:
    """Dedicated biometric evidence domain. Never repairs or skips malformed records."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_symlink():
            raise ValueError("evidence ledger must not be a symlink")

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        records = []
        with self.path.open("rb") as stream:
            raw = stream.read()
        if raw and not raw.endswith(b"\n"):
            raise EOFError("incomplete trailing evidence record")
        for line in raw.splitlines():
            if not line:
                raise ValueError("blank evidence record")
            obj = json.loads(line)
            if not isinstance(obj, dict):
                raise ValueError("evidence record must be an object")
            records.append(obj)
        return records

    def verify(self) -> dict[str, Any]:
        try:
            records = self._read()
        except EOFError as exc:
            return {"status": IntegrityStatus.INCOMPLETE.value, "verified_records": 0, "error": str(exc)}
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            return {"status": IntegrityStatus.INVALID.value, "verified_records": 0, "error": str(exc)}
        previous = GENESIS
        for sequence, record in enumerate(records, 1):
            if record.get("schema_version") != 1 or record.get("sequence") != sequence or record.get("previous_hash") != previous:
                return {"status": IntegrityStatus.INVALID.value, "verified_records": sequence-1,
                        "error": f"chain metadata mismatch at record {sequence}"}
            if record.get("record_hash") != record_hash(record):
                return {"status": IntegrityStatus.INVALID.value, "verified_records": sequence-1,
                        "error": f"record hash mismatch at record {sequence}"}
            previous = record["record_hash"]
        return {"status": IntegrityStatus.VALID.value, "verified_records": len(records),
                "last_hash": previous,
                "note": "Hash integrity does not establish authorship, trusted time, or factual truth."}

    def append(self, event: dict[str, Any]) -> dict[str, Any]:
        status = self.verify()
        if status["status"] != IntegrityStatus.VALID.value:
            raise ValueError(f"refusing to extend evidence ledger: {status['status']}")
        records = self._read()
        record = {"schema_version": 1, "sequence": len(records)+1, "event_id": str(uuid4()),
                  "previous_hash": status["last_hash"], "event": event}
        record["record_hash"] = record_hash(record)
        encoded = canonical_json(record) + b"\n"
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(self.path, flags, 0o600)
        try:
            with os.fdopen(fd, "ab", closefd=False) as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            os.close(fd)
        return record
