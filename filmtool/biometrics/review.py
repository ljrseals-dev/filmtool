"""Explicit human-review decisions for consented 1:1 verification.

The module records a review decision in the biometric evidence ledger. It does
not authenticate reviewers: the host must provide a trusted authorization
assertion obtained from its identity and access-management system.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from .core import VerificationRecord
from .provenance import EvidenceLedger, canonical_json


class ReviewDecisionKind(str, Enum):
    CONFIRM = "CONFIRM"
    DO_NOT_CONFIRM = "DO_NOT_CONFIRM"
    REQUEST_MORE_EVIDENCE = "REQUEST_MORE_EVIDENCE"


@dataclass(frozen=True)
class ReviewerAuthorization:
    reviewer_id: str
    roles: frozenset[str]
    authenticated: bool
    authorization_reference: str


@dataclass(frozen=True)
class ReviewDecision:
    review_id: str
    verification_id: str
    reviewer_id: str
    decision: ReviewDecisionKind
    rationale: str
    reviewed_at: str
    verification_record_sha256: str
    authorization_reference: str


def verification_digest(record: VerificationRecord) -> str:
    """Bind review to the exact immutable verification record presented."""
    payload = {
        "verification_id": record.verification_id,
        "enrollment_id": record.enrollment_id,
        "subject_id": record.subject_id,
        "actor_id": record.actor_id,
        "consent_id": record.consent_id,
        "status": record.status.value,
        "result_state": record.result_state.value,
        "similarity": record.similarity,
        "confidence_label": record.confidence_label,
        "uncertainty": record.uncertainty,
        "quality": record.quality,
        "capture_source": record.capture_source,
        "captured_at": record.captured_at,
        "sample_sha256": record.sample_sha256,
        "provider_id": record.provider_id,
        "provider_version": record.provider_version,
        "threshold_config": record.threshold_config,
        "created_at": record.created_at,
        "synthetic": record.synthetic,
    }
    return hashlib.sha256(canonical_json(payload)).hexdigest()


def record_human_review(
    record: VerificationRecord,
    authorization: ReviewerAuthorization,
    decision: ReviewDecisionKind,
    rationale: str,
    ledger: EvidenceLedger,
    *,
    now: datetime | None = None,
) -> ReviewDecision:
    """Validate separation-of-duties and append a review event.

    Reviewer authentication and role provenance are assertions from the host;
    this function rejects missing assertions but cannot establish their truth.
    """
    if not authorization.authenticated:
        raise PermissionError("reviewer must be authenticated by the host")
    if "biometric_reviewer" not in authorization.roles:
        raise PermissionError("biometric_reviewer role is required")
    if not authorization.reviewer_id or not authorization.authorization_reference:
        raise PermissionError("reviewer identity and authorization reference are required")
    if authorization.reviewer_id in {record.actor_id, record.subject_id}:
        raise PermissionError("reviewer must be independent of the verification actor and subject")
    if not isinstance(decision, ReviewDecisionKind):
        raise ValueError("decision must be a ReviewDecisionKind")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("a non-empty review rationale is required")
    reviewed = now or datetime.now(timezone.utc)
    if reviewed.tzinfo is None:
        raise ValueError("review timestamp must include a timezone")
    reviewed_at = reviewed.astimezone(timezone.utc).isoformat()
    from uuid import uuid4
    result = ReviewDecision(
        review_id=str(uuid4()),
        verification_id=record.verification_id,
        reviewer_id=authorization.reviewer_id,
        decision=decision,
        rationale=rationale.strip(),
        reviewed_at=reviewed_at,
        verification_record_sha256=verification_digest(record),
        authorization_reference=authorization.authorization_reference,
    )
    ledger.append({
        "event_type": "biometric.verification.human_reviewed",
        "review_id": result.review_id,
        "verification_id": result.verification_id,
        "reviewer_id": result.reviewer_id,
        "decision": result.decision.value,
        "rationale": result.rationale,
        "reviewed_at": result.reviewed_at,
        "verification_record_sha256": result.verification_record_sha256,
        "authorization_reference": result.authorization_reference,
        "note": "Review is a separate human decision; it does not rewrite the provider result.",
    })
    return result
