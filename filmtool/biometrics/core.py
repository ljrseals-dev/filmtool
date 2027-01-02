"""Fail-closed consent and explicitly authorized 1:1 verification service."""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Protocol
from uuid import uuid4

from .provenance import EvidenceLedger


class VerificationStatus(str, Enum):
    VERIFIED = "VERIFIED"
    NOT_VERIFIED = "NOT_VERIFIED"
    INDETERMINATE = "INDETERMINATE"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    REJECTED = "REJECTED"


class ResultState(str, Enum):
    COMPLETE = "COMPLETE"
    INCOMPLETE_EVIDENCE = "INCOMPLETE_EVIDENCE"


@dataclass(frozen=True)
class ConsentRecord:
    consent_id: str
    subject_id: str
    actor_id: str
    purpose: str
    scope: str
    issued_at: str
    expires_at: str | None = None
    revoked_at: str | None = None

    def validate(self, *, actor_id: str, subject_id: str, purpose: str,
                 now: datetime | None = None) -> None:
        now = now or datetime.now(timezone.utc)
        if not all((self.consent_id, self.subject_id, self.actor_id, self.purpose)):
            raise PermissionError("consent record is incomplete")
        if self.scope != "BIOMETRIC_1_TO_1":
            raise PermissionError("consent scope must be BIOMETRIC_1_TO_1")
        if self.actor_id != actor_id or self.subject_id != subject_id:
            raise PermissionError("consent subject or actor mismatch")
        if self.purpose != purpose:
            raise PermissionError("consent purpose mismatch")
        if self.revoked_at:
            raise PermissionError("consent has been revoked")
        issued = _parse_time(self.issued_at)
        if issued > now:
            raise PermissionError("consent is not yet effective")
        if self.expires_at and _parse_time(self.expires_at) <= now:
            raise PermissionError("consent has expired")


@dataclass(frozen=True)
class EnrollmentRecord:
    enrollment_id: str
    subject_id: str
    owner_id: str
    consent_id: str
    created_at: str
    provider_id: str
    provider_version: str
    sample_sha256: str
    template_sha256: str
    synthetic: bool = False
    active: bool = True


@dataclass(frozen=True)
class MatchThresholds:
    accept_at: float
    reject_below: float
    min_quality: float = 0.5
    review_margin: float = 0.03

    def __post_init__(self) -> None:
        values = (self.accept_at, self.reject_below, self.min_quality, self.review_margin)
        if any(not math.isfinite(v) for v in values):
            raise ValueError("thresholds must be finite")
        if not (0 <= self.reject_below < self.accept_at <= 1):
            raise ValueError("require 0 <= reject_below < accept_at <= 1")
        if not (0 <= self.min_quality <= 1 and 0 <= self.review_margin <= 1):
            raise ValueError("quality and review margin must be in [0, 1]")


@dataclass(frozen=True)
class VerificationRecord:
    verification_id: str
    enrollment_id: str
    subject_id: str
    actor_id: str
    consent_id: str
    status: VerificationStatus
    result_state: ResultState
    similarity: float | None
    confidence_label: str
    uncertainty: str
    quality: float | None
    capture_source: str
    captured_at: str
    sample_sha256: str
    provider_id: str
    provider_version: str
    threshold_config: dict[str, float]
    created_at: str
    synthetic: bool = False
    reviewer_id: str | None = None
    reviewer_decision: str | None = None


class BiometricProvider(Protocol):
    """Provider interface. Implementations receive only explicitly supplied samples."""

    provider_id: str
    version: str

    def assess_quality(self, sample: bytes) -> float: ...
    def create_template(self, sample: bytes) -> bytes: ...
    def compare(self, enrolled_template: bytes, verification_sample: bytes) -> float: ...


class Store(Protocol):
    def get_consent(self, consent_id: str) -> ConsentRecord | None: ...
    def get_enrollment(self, enrollment_id: str) -> tuple[EnrollmentRecord, bytes] | None: ...
    def save_enrollment(self, record: EnrollmentRecord, encrypted_template: bytes) -> None: ...
    def save_verification(self, record: VerificationRecord) -> None: ...
    def revoke_consent(self, consent_id: str, revoked_at: str) -> None: ...
    def delete_enrollment(self, enrollment_id: str) -> bool: ...


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class VerificationService:
    """Application service; no implicit provider, consent, storage or export authority."""

    def __init__(self, store: Store, cipher, provider: BiometricProvider,
                 ledger: EvidenceLedger, thresholds: MatchThresholds):
        self.store = store
        self.cipher = cipher
        self.provider = provider
        self.ledger = ledger
        self.thresholds = thresholds

    def enroll(self, *, actor_id: str, subject_id: str, consent_id: str,
               purpose: str, sample: bytes, capture_source: str,
               captured_at: str, synthetic: bool = False) -> EnrollmentRecord:
        consent = self.store.get_consent(consent_id)
        if consent is None:
            raise PermissionError("consent record not found")
        consent.validate(actor_id=actor_id, subject_id=subject_id, purpose=purpose)
        if not sample or not capture_source:
            raise ValueError("sample and capture source are required")
        quality = self.provider.assess_quality(sample)
        if not math.isfinite(quality) or not 0 <= quality <= 1:
            raise ValueError("provider returned invalid sample quality")
        if quality < self.thresholds.min_quality:
            raise ValueError("sample quality is below configured minimum")
        template = self.provider.create_template(sample)
        if not isinstance(template, bytes) or not template:
            raise ValueError("provider returned an invalid template")
        now = datetime.now(timezone.utc).isoformat()
        record = EnrollmentRecord(
            enrollment_id=str(uuid4()), subject_id=subject_id, owner_id=actor_id,
            consent_id=consent_id, created_at=now, provider_id=self.provider.provider_id,
            provider_version=self.provider.version, sample_sha256=_sha256(sample),
            template_sha256=_sha256(template), synthetic=synthetic,
        )
        encrypted = self.cipher.encrypt(template)
        self.store.save_enrollment(record, encrypted)
        self.ledger.append({
            "event_type": "biometric.enrollment.created",
            "enrollment_id": record.enrollment_id, "subject_id": subject_id,
            "consent_id": consent_id, "capture_source": capture_source,
            "captured_at": captured_at, "sample_sha256": record.sample_sha256,
            "template_sha256": record.template_sha256, "provider_id": record.provider_id,
            "provider_version": record.provider_version, "synthetic": synthetic,
        })
        return record

    def verify(self, *, actor_id: str, subject_id: str, enrollment_id: str,
               consent_id: str, purpose: str, sample: bytes, capture_source: str,
               captured_at: str, thresholds: MatchThresholds | None = None,
               synthetic: bool = False) -> VerificationRecord:
        # All authorization checks precede decryption and provider invocation.
        consent = self.store.get_consent(consent_id)
        if consent is None:
            raise PermissionError("consent record not found")
        consent.validate(actor_id=actor_id, subject_id=subject_id, purpose=purpose)
        stored = self.store.get_enrollment(enrollment_id)
        if stored is None:
            raise PermissionError("enrollment is unavailable")
        enrollment, encrypted_template = stored
        if not enrollment.active or enrollment.owner_id != actor_id or enrollment.subject_id != subject_id:
            raise PermissionError("enrollment is not authorized for this actor and subject")
        if enrollment.consent_id != consent_id:
            raise PermissionError("verification consent must match enrollment consent")
        if not sample or not capture_source:
            raise ValueError("sample and capture source are required")
        policy = thresholds or self.thresholds
        quality = self.provider.assess_quality(sample)
        if not math.isfinite(quality) or not 0 <= quality <= 1:
            raise ValueError("provider returned invalid sample quality")
        sample_hash = _sha256(sample)
        created = datetime.now(timezone.utc).isoformat()
        common = dict(
            verification_id=str(uuid4()), enrollment_id=enrollment_id, subject_id=subject_id,
            actor_id=actor_id, consent_id=consent_id, result_state=ResultState.COMPLETE,
            confidence_label="NOT_CALIBRATED", uncertainty="Similarity is not a probability or proof of identity.",
            quality=quality, capture_source=capture_source, captured_at=captured_at,
            sample_sha256=sample_hash, provider_id=self.provider.provider_id,
            provider_version=self.provider.version,
            threshold_config={"accept_at": policy.accept_at, "reject_below": policy.reject_below,
                              "min_quality": policy.min_quality, "review_margin": policy.review_margin},
            created_at=created, synthetic=synthetic,
        )
        if quality < policy.min_quality:
            status, similarity, uncertainty = VerificationStatus.INDETERMINATE, None, "Sample quality below configured minimum."
        else:
            template = self.cipher.decrypt(encrypted_template)
            if _sha256(template) != enrollment.template_sha256:
                raise ValueError("encrypted template integrity check failed")
            score = self.provider.compare(template, sample)
            if not math.isfinite(score) or not 0 <= score <= 1:
                raise ValueError("provider returned invalid similarity")
            if (policy.reject_below <= score < policy.accept_at or\n                    abs(score - policy.reject_below) <= policy.review_margin or\n                    abs(score - policy.accept_at) <= policy.review_margin):
                status, uncertainty = VerificationStatus.REVIEW_REQUIRED, "Score is near a decision boundary; human review required."
            elif score >= policy.accept_at:
                status, uncertainty = VerificationStatus.VERIFIED, "Provider threshold met; this is not proof of identity."
            else:
                status, uncertainty = VerificationStatus.NOT_VERIFIED, "Provider threshold not met; this is not proof of identity."
            similarity = score
        record = VerificationRecord(status=status, similarity=similarity, uncertainty=uncertainty, **common)
        self.store.save_verification(record)
        self.ledger.append({
            "event_type": "biometric.verification.completed",
            "verification_id": record.verification_id, "enrollment_id": enrollment_id,
            "consent_id": consent_id, "sample_sha256": sample_hash,
            "provider_id": record.provider_id, "provider_version": record.provider_version,
            "similarity": similarity, "status": status.value, "uncertainty": uncertainty,
            "threshold_config": record.threshold_config, "synthetic": synthetic,
        })
        return record

    def revoke_consent(self, *, actor_id: str, consent_id: str) -> None:
        consent = self.store.get_consent(consent_id)
        if consent is None or consent.actor_id != actor_id:
            raise PermissionError("consent revocation is not authorized")
        now = datetime.now(timezone.utc).isoformat()
        self.store.revoke_consent(consent_id, now)
        self.ledger.append({"event_type": "biometric.consent.revoked", "consent_id": consent_id,
                            "actor_id": actor_id, "revoked_at": now})

    def delete_enrollment(self, *, actor_id: str, enrollment_id: str) -> bool:
        stored = self.store.get_enrollment(enrollment_id)
        if stored is None:
            return False
        enrollment, _ = stored
        if enrollment.owner_id != actor_id:
            raise PermissionError("enrollment deletion is not authorized")
        deleted = self.store.delete_enrollment(enrollment_id)
        if deleted:
            self.ledger.append({"event_type": "biometric.enrollment.deleted",
                                "enrollment_id": enrollment_id, "actor_id": actor_id,
                                "deleted_at": datetime.now(timezone.utc).isoformat()})
        return deleted

    def record_review(self, *, actor_id: str, verification_id: str, decision: str) -> None:
        if decision not in {"CONFIRM", "DECLINE", "APPEAL"}:
            raise ValueError("unsupported reviewer decision")
        # Review records are intentionally delegated to an explicit append-only audit event.
        self.ledger.append({"event_type": "biometric.human_review",
                            "verification_id": verification_id, "reviewer_id": actor_id,
                            "decision": decision, "reviewed_at": datetime.now(timezone.utc).isoformat()})
