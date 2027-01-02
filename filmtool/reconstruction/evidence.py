"""Canonical, tamper-evident reconstruction evidence records."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from enum import Enum
import hashlib
import json
from typing import Any

class EvidenceStatus(str, Enum):
    VALID = "VALID"
    INVALID = "INVALID"

@dataclass(frozen=True)
class EvidenceRecord:
    schema_version: int
    source_sha256: str
    input_width: int
    input_height: int
    pipeline_version: str
    model_id: str | None
    model_sha256: str | None
    dependency_versions: dict[str, str]
    configuration_sha256: str
    artifact_sha256: dict[str, str]
    camera_results: dict[str, Any]
    qa_results: dict[str, Any]
    warnings: tuple[str, ...]
    errors: tuple[str, ...]
    created_at: str
    record_sha256: str

def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def _hash(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()

def _valid_sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)

def create_evidence(*, source_sha256: str, input_width: int, input_height: int,
                    pipeline_version: str, configuration: dict[str, Any],
                    artifact_sha256: dict[str, str] | None = None,
                    model_id: str | None = None, model_sha256: str | None = None,
                    dependency_versions: dict[str, str] | None = None,
                    camera_results: dict[str, Any] | None = None,
                    qa_results: dict[str, Any] | None = None,
                    warnings: tuple[str, ...] = (), errors: tuple[str, ...] = (),
                    created_at: str) -> EvidenceRecord:
    if not _valid_sha256(source_sha256):
        raise ValueError("source digest must be lowercase SHA-256")
    if (model_id is None) != (model_sha256 is None):
        raise ValueError("model_id and model_sha256 must be supplied together")
    if model_sha256 is not None and not _valid_sha256(model_sha256):
        raise ValueError("model digest must be lowercase SHA-256")
    artifacts = artifact_sha256 or {}
    if not isinstance(artifacts, dict) or any(not isinstance(k, str) or not _valid_sha256(v) for k, v in artifacts.items()):
        raise ValueError("artifact digests must be named lowercase SHA-256 values")
    config_hash = _hash(configuration)
    if type(input_width) is not int or type(input_height) is not int or min(input_width, input_height) <= 0:
        raise ValueError("input dimensions must be positive integers")
    if not isinstance(pipeline_version, str) or not pipeline_version or not isinstance(created_at, str) or not created_at:
        raise ValueError("pipeline_version and created_at are required")
    payload = dict(schema_version=1, source_sha256=source_sha256, input_width=input_width,
        input_height=input_height, pipeline_version=pipeline_version, model_id=model_id,
        model_sha256=model_sha256, dependency_versions=dependency_versions or {},
        configuration_sha256=config_hash, artifact_sha256=artifacts,
        camera_results=camera_results or {}, qa_results=qa_results or {},
        warnings=warnings, errors=errors, created_at=created_at)
    return EvidenceRecord(**payload, record_sha256=_hash(payload))

def verify_evidence(record: EvidenceRecord | dict[str, Any]) -> EvidenceStatus:
    try:
        data = asdict(record) if isinstance(record, EvidenceRecord) else dict(record)
        expected = data.pop("record_sha256", None)
        actual = _hash(data)
    except (TypeError, ValueError, AttributeError):
        return EvidenceStatus.INVALID
    return EvidenceStatus.VALID if _valid_sha256(expected) and expected == actual else EvidenceStatus.INVALID
