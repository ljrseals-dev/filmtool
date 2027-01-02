from datetime import datetime, timezone

import pytest

from filmtool.biometrics import ConsentRecord, EvidenceLedger, MatchThresholds, SQLiteBiometricStore, VerificationService
from filmtool.biometrics.core import VerificationStatus
from filmtool.biometrics.review import (
    ReviewDecisionKind,
    ReviewerAuthorization,
    record_human_review,
)


class Cipher:
    def encrypt(self, value):
        return value[::-1]

    def decrypt(self, value):
        return value[::-1]


class Provider:
    provider_id = "review.test"
    version = "1"

    def assess_quality(self, sample):
        return 1.0

    def create_template(self, sample):
        return sample

    def compare(self, enrolled_template, verification_sample):
        return 0.8


def prepared(tmp_path):
    cipher = Cipher()
    store = SQLiteBiometricStore(tmp_path / "review.sqlite3", cipher)
    store.save_consent(ConsentRecord(
        "consent", "subject", "actor", "test", "BIOMETRIC_1_TO_1",
        "2027-01-01T00:00:00+00:00",
    ))
    ledger = EvidenceLedger(tmp_path / "review.jsonl")
    service = VerificationService(
        store, cipher, Provider(), ledger, MatchThresholds(0.9, 0.2)
    )
    enrollment = service.enroll(
        actor_id="actor", subject_id="subject", consent_id="consent",
        purpose="test", sample=b"sample", capture_source="fixture",
        captured_at="2027-01-01T00:00:00Z", synthetic=True,
    )
    result = service.verify(
        actor_id="actor", subject_id="subject",
        enrollment_id=enrollment.enrollment_id, consent_id="consent",
        purpose="test", sample=b"sample", capture_source="fixture",
        captured_at="2027-01-01T00:01:00Z", synthetic=True,
    )
    return result, ledger


def auth(**changes):
    values = dict(
        reviewer_id="independent-reviewer",
        roles=frozenset({"biometric_reviewer"}),
        authenticated=True,
        authorization_reference="iam:review:123",
    )
    values.update(changes)
    return ReviewerAuthorization(**values)


def test_review_is_separate_audited_decision(tmp_path):
    record, ledger = prepared(tmp_path)
    review = record_human_review(
        record, auth(), ReviewDecisionKind.REQUEST_MORE_EVIDENCE,
        "Capture quality and context require another human-reviewed sample.",
        ledger, now=datetime(2027, 1, 2, tzinfo=timezone.utc),
    )
    assert review.verification_id == record.verification_id
    assert review.verification_record_sha256
    assert record.status is VerificationStatus.REVIEW_REQUIRED or record.status is VerificationStatus.NOT_VERIFIED
    assert ledger.verify()["status"] == "VALID"
    events = ledger._read()
    assert events[-1]["event"]["event_type"] == "biometric.verification.human_reviewed"


@pytest.mark.parametrize("authorization", [
    auth(authenticated=False),
    auth(roles=frozenset({"viewer"})),
    auth(reviewer_id="actor"),
    auth(reviewer_id="subject"),
    auth(authorization_reference=""),
])
def test_review_rejects_unauthenticated_or_non_independent_reviewer(tmp_path, authorization):
    record, ledger = prepared(tmp_path)
    before = ledger.verify()["verified_records"]
    with pytest.raises(PermissionError):
        record_human_review(
            record, authorization, ReviewDecisionKind.CONFIRM,
            "Reviewed record.", ledger,
        )
    assert ledger.verify()["verified_records"] == before


def test_review_requires_reason_and_valid_decision(tmp_path):
    record, ledger = prepared(tmp_path)
    before = ledger.verify()["verified_records"]
    with pytest.raises(ValueError):
        record_human_review(record, auth(), ReviewDecisionKind.CONFIRM, "  ", ledger)
    with pytest.raises(ValueError):
        record_human_review(record, auth(), "CONFIRM", "Reason", ledger)
    assert ledger.verify()["verified_records"] == before


def test_review_timestamp_must_be_timezone_aware(tmp_path):
    record, ledger = prepared(tmp_path)
    with pytest.raises(ValueError):
        record_human_review(
            record, auth(), ReviewDecisionKind.DO_NOT_CONFIRM,
            "Independent review.", ledger, now=datetime(2027, 1, 2),
        )
