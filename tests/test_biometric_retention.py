from datetime import datetime, timedelta, timezone

import pytest

from filmtool.biometrics.core import EnrollmentRecord
from filmtool.biometrics.retention import (
    RetentionDisposition,
    RetentionPolicy,
    evaluate_retention,
    plan_retention,
)


def enrollment(enrollment_id: str, created_at: str) -> EnrollmentRecord:
    return EnrollmentRecord(
        enrollment_id=enrollment_id,
        subject_id="subject",
        owner_id="owner",
        consent_id="consent",
        created_at=created_at,
        provider_id="synthetic.test",
        provider_version="1",
        sample_sha256="a" * 64,
        template_sha256="b" * 64,
    )


def test_retention_before_deadline_is_retain():
    record = enrollment("e1", "2027-01-01T00:00:00Z")
    decision = evaluate_retention(
        record,
        RetentionPolicy(timedelta(days=30)),
        now=datetime(2027, 1, 30, tzinfo=timezone.utc),
    )
    assert decision.disposition is RetentionDisposition.RETAIN


def test_retention_at_deadline_is_eligible_not_deleted():
    record = enrollment("e1", "2027-01-01T00:00:00Z")
    decision = evaluate_retention(
        record,
        RetentionPolicy(timedelta(days=30)),
        now=datetime(2027, 1, 31, tzinfo=timezone.utc),
    )
    assert decision.disposition is RetentionDisposition.ELIGIBLE_FOR_DELETION
    assert decision.enrollment_id == "e1"


def test_legal_hold_overrides_expired_age():
    record = enrollment("e1", "2026-01-01T00:00:00Z")
    decision = evaluate_retention(
        record,
        RetentionPolicy(timedelta(days=1), frozenset({"e1"})),
        now=datetime(2027, 1, 1, tzinfo=timezone.utc),
    )
    assert decision.disposition is RetentionDisposition.LEGAL_HOLD


def test_plan_is_sorted_and_does_not_mutate_records():
    records = [
        enrollment("z", "2027-01-01T00:00:00Z"),
        enrollment("a", "2027-01-01T00:00:00Z"),
    ]
    plan = plan_retention(
        records,
        RetentionPolicy(timedelta(days=2)),
        now=datetime(2027, 1, 2, tzinfo=timezone.utc),
    )
    assert [item.enrollment_id for item in plan] == ["a", "z"]
    assert [item.created_at for item in records] == [
        "2027-01-01T00:00:00Z", "2027-01-01T00:00:00Z"
    ]


@pytest.mark.parametrize("created_at", ["not-a-date", "2027-01-01T00:00:00"])
def test_invalid_or_naive_created_at_fails_closed(created_at):
    with pytest.raises(ValueError):
        evaluate_retention(
            enrollment("e1", created_at),
            RetentionPolicy(timedelta(days=1)),
            now=datetime(2027, 1, 2, tzinfo=timezone.utc),
        )


def test_naive_now_fails_closed():
    with pytest.raises(ValueError):
        evaluate_retention(
            enrollment("e1", "2027-01-01T00:00:00Z"),
            RetentionPolicy(timedelta(days=1)),
            now=datetime(2027, 1, 2),
        )


def test_non_positive_retention_rejected():
    with pytest.raises(ValueError):
        RetentionPolicy(timedelta(0))
