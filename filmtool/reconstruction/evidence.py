"""Canonical, tamper-evident reconstruction evidence records."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from enum import Enum
import hashlib, json, math
from typing import Any

class EvidenceStatus(str, Enum):
    VALID="VALID"; INVALID="INVALID"

@dataclass(frozen=True)
class EvidenceRecord:
    schema_version: int
    source_sha256: str
    input_width: int
    input_height: int
    pipeline_version: str
    model_id: str | None
    model_sha256: str | None
    dependency_versions: dict[str,str]
    configuration_sha256: str
    artifact_sha256: dict[str,str]
    camera_results: dict[str,Any]
    qa_results: dict[str,Any]
    warnings: tuple[str,...]
    errors: tuple[str,...]
    created_at: str
    record_sha256: str

def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def _hash(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()

def create_evidence(*, source_sha256: str, input_width: int, input_height: int,
                    pipeline_version: str, configuration: dict[str,Any],
                    artifact_sha256: dict[str,str] | None = None,
                    model_id: str | None = None, model_sha256: str | None = None,
                    dependency_versions: dict[str,str] | None = None,
                    camera_results: dict[str,Any] | None = None,
                    qa_results: dict[str,Any] | None = None,
                    warnings: tuple[str,...] = (), errors: tuple[str,...] = (),
                    created_at: str) -> EvidenceRecord:
    for name,digest in [("source",source_sha256),("configuration",_hash(configuration)),
                        *[(k,v) for k,v in (artifact_sha256 or {}).items()]]:
        if not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError(f"{name} digest must be lowercase SHA-256")
    if type(input_width) is not int or type(input_height) is not int or min(input_width,input_height)<=0:
        raise ValueError("input dimensions must be positive integers")
    if not pipeline_version or not created_at: raise ValueError("pipeline_version and created_at are required")
    payload=dict(schema_version=1,source_sha256=source_sha256,input_width=input_width,input_height=input_height,
        pipeline_version=pipeline_version,model_id=model_id,model_sha256=model_sha256,
        dependency_versions=dependency_versions or {},configuration_sha256=_hash(configuration),
        artifact_sha256=artifact_sha256 or {},camera_results=camera_results or {},qa_results=qa_results or {},
        warnings=warnings,errors=errors,created_at=created_at)
    digest=_hash(payload)
    return EvidenceRecord(**payload,record_sha256=digest)

def verify_evidence(record: EvidenceRecord | dict[str,Any]) -> EvidenceStatus:
    data=asdict(record) if isinstance(record,EvidenceRecord) else dict(record)
    expected=data.pop("record_sha256",None)
    try: actual=_hash(data)
    except (TypeError,ValueError): return EvidenceStatus.INVALID
    return EvidenceStatus.VALID if isinstance(expected,str) and expected==actual else EvidenceStatus.INVALID
