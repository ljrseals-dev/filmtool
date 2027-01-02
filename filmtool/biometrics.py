"""Consent-gated 1:1 biometric verification and tamper-evident provenance.

This module compares caller-supplied feature vectors only. It does not capture
media, extract biometric features, identify unknown people, or persist templates.
Production deployments must provide a separately reviewed feature extractor and
secure template store; neither is included here.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import re
import uuid
from typing import Any, Mapping, Protocol, Sequence


_HEX_256 = re.compile(r"^[0-9a-f]{64}$")
GENESIS_HASH = "0" * 64


def _utc(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError(f"{field} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _valid_digest(value: str, field: str) -> str:
    if not isinstance(value, str) or not _HEX_256.fullmatch(value):
        raise ValueError(f"{field} must be a lowercase SHA-256 hex digest")
    return value


@dataclass(frozen=True)
class ConsentGrant:
    """Explicit, purpose-limited consent for one subject."""

    consent_id: str
    subject_id: str
    purpose: str
    granted_at: datetime
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    granted: bool = True

    def __post_init__(self) -> None:
        if not self.consent_id.strip() or not self.subject_id.strip():
            raise ValueError("consent_id and subject_id are required")
        if not self.purpose.strip():
            raise ValueError("consent purpose is required")
        granted = _utc(self.granted_at, "granted_at")
        if self.expires_at is not None:
            expires = _utc(self.expires_at, "expires_at")
            if expires <= granted:
                raise ValueError("expires_at must be later than granted_at")
        if self.revoked_at is not None:
            _utc(self.revoked_at, "revoked_at")

    def permits(self, subject_id: str, purpose: str, at: datetime) -> bool:
        moment = _utc(at, "at")
        if not self.granted or subject_id != self.subject_id or purpose != self.purpose:
            return False
        if moment < _utc(self.granted_at, "granted_at"):
            return False
        if self.expires_at is not None and moment >= _utc(self.expires_at, "expires_at"):
            return False
        if self.revoked_at is not None and moment >= _utc(self.revoked_at, "revoked_at"):
            return False
        return True


@dataclass(frozen=True)
class MatchEvidence:
    """Already-extracted feature vectors and their source hashes.

    Vectors are transient inputs and are never copied into provenance records.
    """

    reference_features: tuple[float, ...]
    probe_features: tuple[float, ...]
    reference_source_sha256: str
    probe_source_sha256: str
    reference_quality: float = 1.0
    probe_quality: float = 1.0

    def __post_init__(self) -> None:
        _valid_digest(self.reference_source_sha256, "reference_source_sha256")
        _valid_digest(self.probe_source_sha256, "probe_source_sha256")
        for name, vector in (
            ("reference_features", self.reference_features),
            ("probe_features", self.probe_features),
        ):
            if not isinstance(vector, tuple) or len(vector) < 2:
                raise ValueError(f"{name} must be a tuple with at least two values")
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in vector):
                raise ValueError(f"{name} must contain only finite numeric values")
        if len(self.reference_features) != len(self.probe_features):
            raise ValueError("feature vector dimensions must match")
        for name, quality in (("reference_quality", self.reference_quality), ("probe_quality", self.probe_quality)):
            if isinstance(quality, bool) or not isinstance(quality, (int, float)) or not math.isfinite(quality) or not 0 <= quality <= 1:
                raise ValueError(f"{name} must be finite and between 0 and 1")

    @property
    def reference_template_sha256(self) -> str:
        return sha256_bytes(_canonical([float(v) for v in self.reference_features]))

    @property
    def probe_template_sha256(self) -> str:
        return sha256_bytes(_canonical([float(v) for v in self.probe_features]))


class MatchingProvider(Protocol):
    provider_id: str
    version: str

    def similarity(self, reference: Sequence[float], probe: Sequence[float]) -> float:
        """Return a finite similarity score in the closed interval [0, 1]."""


@dataclass(frozen=True)
class CosineEmbeddingProvider:
    """Reference implementation for synthetic/precomputed embeddings only."""

    provider_id: str = "filmtool.cosine-embedding"
    version: str = "1.0.0"

    def similarity(self, reference: Sequence[float], probe: Sequence[float]) -> float:
        if len(reference) != len(probe) or len(reference) < 2:
            raise ValueError("embedding dimensions must match and contain at least two values")
        dot = sum(float(a) * float(b) for a, b in zip(reference, probe))
        norm_a = math.sqrt(sum(float(a) ** 2 for a in reference))
        norm_b = math.sqrt(sum(float(b) ** 2 for b in probe))
        if norm_a == 0 or norm_b == 0:
            raise ValueError("zero-length embeddings cannot be compared")
        cosine = dot / (norm_a * norm_b)
        return max(0.0, min(1.0, (cosine + 1.0) / 2.0))


@dataclass(frozen=True)
class ProvenanceRecord:
    sequence: int
    operation_id: str
    event_type: str
    created_at: str
    payload: Mapping[str, Any]
    previous_hash: str
    record_hash: str


class ProvenanceLedger:
    """Append-only in-memory SHA-256 chain; not a signature or trusted timestamp."""

    def __init__(self) -> None:
        self._records: list[ProvenanceRecord] = []

    @property
    def records(self) -> tuple[ProvenanceRecord, ...]:
        return tuple(self._records)

    def append(self, event_type: str, payload: Mapping[str, Any], *, at: datetime | None = None) -> ProvenanceRecord:
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type is required")
        if not isinstance(payload, Mapping):
            raise ValueError("payload must be a mapping")
        created = _utc(at or _now(), "at").isoformat()
        safe_payload = json.loads(_canonical(dict(payload)))
        previous = self._records[-1].record_hash if self._records else GENESIS_HASH
        sequence = len(self._records) + 1
        operation_id = str(uuid.uuid4())
        body = {
            "sequence": sequence,
            "operation_id": operation_id,
            "event_type": event_type,
            "created_at": created,
            "payload": safe_payload,
            "previous_hash": previous,
        }
        record_hash = sha256_bytes(_canonical(body))
        record = ProvenanceRecord(
            sequence, operation_id, event_type, created, safe_payload, previous, record_hash
        )
        self._records.append(record)
        return record

    def verify(self) -> bool:
        previous = GENESIS_HASH
        for expected_sequence, record in enumerate(self._records, start=1):
            if record.sequence != expected_sequence or record.previous_hash != previous:
                return False
            body = {
                "sequence": record.sequence,
                "operation_id": record.operation_id,
                "event_type": record.event_type,
                "created_at": record.created_at,
                "payload": dict(record.payload),
                "previous_hash": record.previous_hash,
            }
            try:
                calculated = sha256_bytes(_canonical(body))
            except (TypeError, ValueError):
                return False
            if calculated != record.record_hash:
                return False
            previous = record.record_hash
        return True

    def export(self) -> list[dict[str, Any]]:
        return [
            {
                "sequence": item.sequence,
                "operation_id": item.operation_id,
                "event_type": item.event_type,
                "created_at": item.created_at,
                "payload": dict(item.payload),
                "previous_hash": item.previous_hash,
                "record_hash": item.record_hash,
            }
            for item in self._records
        ]


@dataclass(frozen=True)
class VerificationResult:
    status: str
    similarity: float | None
    threshold: float
    operation_id: str
    provenance_hash: str
    reason: str


class BiometricVerificationEngine:
    """Consent-gated 1:1 comparison of precomputed feature vectors."""

    def __init__(
        self,
        provider: MatchingProvider | None = None,
        *,
        threshold: float = 0.82,
        minimum_quality: float = 0.5,
        ledger: ProvenanceLedger | None = None,
    ) -> None:
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold) or not 0 <= threshold <= 1:
            raise ValueError("threshold must be finite and between 0 and 1")
        if isinstance(minimum_quality, bool) or not isinstance(minimum_quality, (int, float)) or not math.isfinite(minimum_quality) or not 0 <= minimum_quality <= 1:
            raise ValueError("minimum_quality must be finite and between 0 and 1")
        self.provider = provider or CosineEmbeddingProvider()
        self.threshold = float(threshold)
        self.minimum_quality = float(minimum_quality)
        self.ledger = ledger or ProvenanceLedger()

    def verify(
        self,
        *,
        reference_subject_id: str,
        claimed_subject_id: str,
        consent: ConsentGrant,
        evidence: MatchEvidence,
        at: datetime | None = None,
    ) -> VerificationResult:
        moment = _utc(at or _now(), "at")
        if not reference_subject_id or not claimed_subject_id:
            raise ValueError("reference_subject_id and claimed_subject_id are required")
        if reference_subject_id != claimed_subject_id:
            raise PermissionError("only consented 1:1 verification of the claimed subject is supported")
        if not consent.permits(claimed_subject_id, "biometric_verification", moment):
            raise PermissionError("valid, unrevoked biometric_verification consent is required")

        provider_id = str(self.provider.provider_id)
        provider_version = str(self.provider.version)
        quality_ok = min(evidence.reference_quality, evidence.probe_quality) >= self.minimum_quality
        similarity: float | None = None
        if quality_ok:
            similarity = float(self.provider.similarity(evidence.reference_features, evidence.probe_features))
            if not math.isfinite(similarity) or not 0 <= similarity <= 1:
                raise ValueError("matching provider returned an invalid similarity score")
            status = "VERIFIED" if similarity >= self.threshold else "NOT_VERIFIED"
            reason = "similarity_met_threshold" if status == "VERIFIED" else "similarity_below_threshold"
        else:
            status = "INDETERMINATE"
            reason = "sample_quality_below_minimum"

        record = self.ledger.append(
            "biometric.1to1.verification",
            {
                "reference_subject_id": reference_subject_id,
                "claimed_subject_id": claimed_subject_id,
                "consent_id": consent.consent_id,
                "consent_purpose": consent.purpose,
                "provider_id": provider_id,
                "provider_version": provider_version,
                "reference_source_sha256": evidence.reference_source_sha256,
                "probe_source_sha256": evidence.probe_source_sha256,
                "reference_template_sha256": evidence.reference_template_sha256,
                "probe_template_sha256": evidence.probe_template_sha256,
                "reference_quality": evidence.reference_quality,
                "probe_quality": evidence.probe_quality,
                "minimum_quality": self.minimum_quality,
                "threshold": self.threshold,
                "similarity": similarity,
                "status": status,
                "reason": reason,
                "interpretation": "similarity is not a probability or proof of identity",
            },
            at=moment,
        )
        return VerificationResult(status, similarity, self.threshold, record.operation_id, record.record_hash, reason)
