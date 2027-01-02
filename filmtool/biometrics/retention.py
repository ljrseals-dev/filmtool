"""Deterministic retention decisions for biometric enrollments.

This module deliberately does not schedule jobs or delete data. A host must
review the plan, enforce authorization, coordinate backups/replicas, and record
the outcome in its evidence system.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

from .core import EnrollmentRecord


class RetentionDisposition(str, Enum):
    RETAIN = "RETAIN"
    ELIGIBLE_FOR_DELETION = "ELIGIBLE_FOR_DELETION"
    LEGAL_HOLD = "LEGAL_HOLD"


@dataclass(frozen=True)
class RetentionPolicy:
    max_age: timedelta
    legal_hold_enrollment_ids: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if self.max_age <= timedelta(0):
            raise ValueError("max_age must be greater than zero")


@dataclass(frozen=True)
class RetentionDecision:
    enrollment_id: str
    disposition: RetentionDisposition
    expires_at: str
    reason: str


def _aware_utc(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise ValueError("created_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError("created_at must include a timezone")
    return parsed.astimezone(timezone.utc)


def evaluate_retention(
    enrollment: EnrollmentRecord,
    policy: RetentionPolicy,
    *,
    now: datetime | None = None,
) -> RetentionDecision:
    """Evaluate one enrollment; never performs deletion or mutates storage."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now must include a timezone")
    current = current.astimezone(timezone.utc)
    created = _aware_utc(enrollment.created_at)
    expires = created + policy.max_age
    if enrollment.enrollment_id in policy.legal_hold_enrollment_ids:
        disposition = RetentionDisposition.LEGAL_HOLD
        reason = "enrollment is covered by an explicit legal hold"
    elif current >= expires:
        disposition = RetentionDisposition.ELIGIBLE_FOR_DELETION
        reason = "configured maximum age has elapsed"
    else:
        disposition = RetentionDisposition.RETAIN
        reason = "configured maximum age has not elapsed"
    return RetentionDecision(
        enrollment_id=enrollment.enrollment_id,
        disposition=disposition,
        expires_at=expires.isoformat(),
        reason=reason,
    )


def plan_retention(
    enrollments: list[EnrollmentRecord],
    policy: RetentionPolicy,
    *,
    now: datetime | None = None,
) -> tuple[RetentionDecision, ...]:
    """Return a stable, read-only plan sorted by enrollment identifier."""
    return tuple(
        evaluate_retention(item, policy, now=now)
        for item in sorted(enrollments, key=lambda record: record.enrollment_id)
    )
