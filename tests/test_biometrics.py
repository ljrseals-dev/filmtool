from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

from filmtool.biometrics import (
    ConsentRecord, EvidenceLedger, MatchThresholds, SQLiteBiometricStore,
    VerificationService,
)
from filmtool.biometrics.core import VerificationStatus
from filmtool.biometrics.provenance import IntegrityStatus


class TestCipher:
    """Test-only reversible cipher; never use for real biometric data."""
    def encrypt(self, plaintext: bytes) -> bytes:
        return bytes(b ^ 0xA5 for b in plaintext)
    def decrypt(self, ciphertext: bytes) -> bytes:
        return self.encrypt(ciphertext)


class SyntheticProvider:
    provider_id = "test.synthetic"
    version = "1"
    def assess_quality(self, sample: bytes) -> float:
        return 1.0 if sample else 0.0
    def create_template(self, sample: bytes) -> bytes:
        return hashlib.sha256(sample).digest()
    def compare(self, enrolled_template: bytes, verification_sample: bytes) -> float:
        return 0.99 if enrolled_template == hashlib.sha256(verification_sample).digest() else 0.1


def setup(tmp_path):
    cipher = TestCipher()
    store = SQLiteBiometricStore(tmp_path / "bio.sqlite3", cipher)
    now = datetime.now(timezone.utc)
    consent = ConsentRecord("c1", "subject-1", "actor-1", "personal-verification",
                            "BIOMETRIC_1_TO_1", now.isoformat(),
                            (now + timedelta(days=1)).isoformat())
    store.save_consent(consent)
    ledger = EvidenceLedger(tmp_path / "biometric-evidence.jsonl")
    service = VerificationService(store, cipher, SyntheticProvider(), ledger,
                                  MatchThresholds(0.9, 0.2, 0.5, 0.02))
    return store, consent, ledger, service


def test_authorized_1_to_1_verification(tmp_path):
    _, _, ledger, service = setup(tmp_path)
    enrollment = service.enroll(actor_id="actor-1", subject_id="subject-1", consent_id="c1",
                                purpose="personal-verification", sample=b"synthetic-A",
                                capture_source="synthetic-fixture", captured_at="2027-01-02T00:00:00Z",
                                synthetic=True)
    result = service.verify(actor_id="actor-1", subject_id="subject-1",
                            enrollment_id=enrollment.enrollment_id, consent_id="c1",
                            purpose="personal-verification", sample=b"synthetic-A",
                            capture_source="synthetic-fixture", captured_at="2027-01-02T00:01:00Z",
                            synthetic=True)
    assert result.status is VerificationStatus.VERIFIED
    assert result.similarity == 0.99
    assert result.confidence_label == "NOT_CALIBRATED"
    assert ledger.verify()["status"] == IntegrityStatus.VALID.value


def test_missing_consent_has_no_provider_or_storage_side_effect(tmp_path):
    store, _, ledger, service = setup(tmp_path)
    before = ledger.verify()["verified_records"]
    with pytest.raises(PermissionError):
        service.enroll(actor_id="actor-1", subject_id="subject-1", consent_id="missing",
                       purpose="personal-verification", sample=b"synthetic",
                       capture_source="fixture", captured_at="2027-01-02T00:00:00Z", synthetic=True)
    assert ledger.verify()["verified_records"] == before


def test_revoked_consent_rejected(tmp_path):
    store, _, _, service = setup(tmp_path)
    service.revoke_consent(actor_id="actor-1", consent_id="c1")
    with pytest.raises(PermissionError):
        service.enroll(actor_id="actor-1", subject_id="subject-1", consent_id="c1",
                       purpose="personal-verification", sample=b"x",
                       capture_source="fixture", captured_at="2027-01-02T00:00:00Z")


def test_unauthorized_reference_rejected_before_match(tmp_path):
    _, _, ledger, service = setup(tmp_path)
    enrollment = service.enroll(actor_id="actor-1", subject_id="subject-1", consent_id="c1",
                                purpose="personal-verification", sample=b"A",
                                capture_source="fixture", captured_at="2027-01-02T00:00:00Z")
    before = ledger.verify()["verified_records"]
    with pytest.raises(PermissionError):
        service.verify(actor_id="intruder", subject_id="subject-1",
                       enrollment_id=enrollment.enrollment_id, consent_id="c1",
                       purpose="personal-verification", sample=b"A",
                       capture_source="fixture", captured_at="2027-01-02T00:01:00Z")
    assert ledger.verify()["verified_records"] == before


def test_threshold_configuration_validation():
    with pytest.raises(ValueError):
        MatchThresholds(0.2, 0.3)


def test_tampered_evidence_is_detected(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.jsonl")
    ledger.append({"event_type": "synthetic", "synthetic": True})
    path = tmp_path / "events.jsonl"
    data = json.loads(path.read_text())
    data["event"]["synthetic"] = False
    path.write_text(json.dumps(data) + "\n")
    assert ledger.verify()["status"] == IntegrityStatus.INVALID.value


def test_incomplete_evidence_is_not_repaired(tmp_path):
    path = tmp_path / "events.jsonl"
    path.write_bytes(b'{"partial":')
    ledger = EvidenceLedger(path)
    assert ledger.verify()["status"] == IntegrityStatus.INCOMPLETE.value
    with pytest.raises(ValueError):
        ledger.append({"event_type": "must-not-append"})


def test_enrollment_deletion(tmp_path):
    _, _, _, service = setup(tmp_path)
    enrollment = service.enroll(actor_id="actor-1", subject_id="subject-1", consent_id="c1",
                                purpose="personal-verification", sample=b"A",
                                capture_source="fixture", captured_at="2027-01-02T00:00:00Z")
    assert service.delete_enrollment(actor_id="actor-1", enrollment_id=enrollment.enrollment_id)
    assert service.store.get_enrollment(enrollment.enrollment_id) is None


def test_synthetic_label_is_explicit(tmp_path):
    _, _, _, service = setup(tmp_path)
    enrollment = service.enroll(actor_id="actor-1", subject_id="subject-1", consent_id="c1",
                                purpose="personal-verification", sample=b"synthetic",
                                capture_source="fixture", captured_at="2027-01-02T00:00:00Z",
                                synthetic=True)
    assert enrollment.synthetic is True


def test_export_is_not_provided_by_core():
    # No raw-template or evidence export API is exposed by this service.
    assert not hasattr(VerificationService, "export_template")

def test_scores_near_decision_boundaries_require_review(tmp_path):
    _, _, _, service = setup(tmp_path)
    enrollment = service.enroll(actor_id="actor-1", subject_id="subject-1", consent_id="c1",
                                purpose="personal-verification", sample=b"A",
                                capture_source="fixture", captured_at="2027-01-02T00:00:00Z",
                                synthetic=True)
    class NearBoundaryProvider(SyntheticProvider):
        def compare(self, enrolled_template, verification_sample):
            return 0.19
    service.provider = NearBoundaryProvider()
    # A score near the configured reject boundary must be escalated.
    result = service.verify(actor_id="actor-1", subject_id="subject-1",
                            enrollment_id=enrollment.enrollment_id, consent_id="c1",
                            purpose="personal-verification", sample=b"B",
                            capture_source="fixture", captured_at="2027-01-02T00:01:00Z",
                            synthetic=True)
    assert result.status is VerificationStatus.REVIEW_REQUIRED


def test_invalid_provider_score_fails_closed(tmp_path):
    _, _, _, service = setup(tmp_path)
    enrollment = service.enroll(actor_id="actor-1", subject_id="subject-1", consent_id="c1",
                                purpose="personal-verification", sample=b"A",
                                capture_source="fixture", captured_at="2027-01-02T00:00:00Z")
    class InvalidScoreProvider(SyntheticProvider):
        def compare(self, enrolled_template, verification_sample):
            return float("nan")
    service.provider = InvalidScoreProvider()
    with pytest.raises(ValueError):
        service.verify(actor_id="actor-1", subject_id="subject-1",
                       enrollment_id=enrollment.enrollment_id, consent_id="c1",
                       purpose="personal-verification", sample=b"A",
                       capture_source="fixture", captured_at="2027-01-02T00:01:00Z")

def test_synthetic_and_non_synthetic_evidence_cannot_be_mixed(tmp_path):
    _, _, ledger, service = setup(tmp_path)
    enrollment = service.enroll(actor_id="actor-1", subject_id="subject-1", consent_id="c1",
                                purpose="personal-verification", sample=b"synthetic-A",
                                capture_source="synthetic-fixture",
                                captured_at="2027-01-02T00:00:00Z", synthetic=True)
    before = ledger.verify()["verified_records"]
    with pytest.raises(PermissionError):
        service.verify(actor_id="actor-1", subject_id="subject-1",
                       enrollment_id=enrollment.enrollment_id, consent_id="c1",
                       purpose="personal-verification", sample=b"synthetic-A",
                       capture_source="sensor", captured_at="2027-01-02T00:01:00Z",
                       synthetic=False)
    assert ledger.verify()["verified_records"] == before

def test_ed25519_checkpoint_signature_and_tamper_detection():
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from filmtool.biometrics.signing import Ed25519CheckpointSigner, verify_checkpoint

    seed = bytes(range(32))
    private = Ed25519PrivateKey.from_private_bytes(seed)
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    # Use a temporary path rather than any user evidence.
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        ledger = EvidenceLedger(__import__("pathlib").Path(directory) / "events.jsonl")
        ledger.append({"event_type": "synthetic.test", "synthetic": True})
        checkpoint = Ed25519CheckpointSigner(seed, key_id="ci-test-key").create_checkpoint(ledger)
        assert verify_checkpoint(checkpoint, trusted_public_key=public, expected_key_id="ci-test-key")
        modified = {**checkpoint, "last_hash": "f" * 64}
        assert not verify_checkpoint(modified, trusted_public_key=public, expected_key_id="ci-test-key")
        assert not verify_checkpoint(checkpoint, trusted_public_key=public, expected_key_id="wrong-key")


def test_provider_identity_and_version_must_match_enrollment(tmp_path):
    _, _, ledger, service = setup(tmp_path)
    enrollment = service.enroll(
        actor_id="actor-1", subject_id="subject-1", consent_id="c1",
        purpose="personal-verification", sample=b"reference",
        capture_source="synthetic-fixture", captured_at="2027-01-02T00:00:00Z",
        synthetic=True,
    )
    class ChangedProvider(SyntheticProvider):
        provider_id = "different.provider"
        version = "2"
    service.provider = ChangedProvider()
    before = ledger.verify()["verified_records"]
    with pytest.raises(PermissionError, match="provider identity/version"):
        service.verify(
            actor_id="actor-1", subject_id="subject-1",
            enrollment_id=enrollment.enrollment_id, consent_id="c1",
            purpose="personal-verification", sample=b"reference",
            capture_source="synthetic-fixture", captured_at="2027-01-02T00:01:00Z",
            synthetic=True,
        )
    assert ledger.verify()["verified_records"] == before


@pytest.mark.parametrize("captured_at", ["not-a-time", "2027-01-02T00:00:00"])
def test_capture_timestamp_must_be_valid_and_timezone_aware(tmp_path, captured_at):
    _, _, ledger, service = setup(tmp_path)
    before = ledger.verify()["verified_records"]
    with pytest.raises(ValueError):
        service.enroll(
            actor_id="actor-1", subject_id="subject-1", consent_id="c1",
            purpose="personal-verification", sample=b"reference",
            capture_source="synthetic-fixture", captured_at=captured_at,
            synthetic=True,
        )
    assert ledger.verify()["verified_records"] == before
