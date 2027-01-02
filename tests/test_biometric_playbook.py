import pytest

from filmtool.biometric_playbook import build_biometric_provenance_prompt


def test_prompt_uses_only_allowlisted_non_biometric_metadata():
    prompt = build_biometric_provenance_prompt({
        "consent_record_id": "consent-1",
        "reference_record_id": "enrollment-1",
        "verification_record_id": "verify-1",
        "result_status": "REVIEW_REQUIRED",
        "threshold": 0.91,
        "provenance_hash": "a" * 64,
    })
    assert "consented 1:1" in prompt
    assert "similarity proves identity" in prompt
    assert "consent-1" in prompt
    assert "REVIEW_REQUIRED" in prompt


def test_prompt_rejects_raw_biometric_or_unknown_fields():
    with pytest.raises(ValueError):
        build_biometric_provenance_prompt({
            "consent_record_id": "c1",
            "reference_record_id": "e1",
            "raw_sample": "not-allowed",
        })


def test_prompt_requires_consent_and_reference_record():
    with pytest.raises(ValueError):
        build_biometric_provenance_prompt({"provider_id": "provider"})


@pytest.mark.parametrize("threshold", [True, float("nan"), float("inf"), -0.1, 1.1])
def test_prompt_rejects_invalid_threshold(threshold):
    with pytest.raises(ValueError):
        build_biometric_provenance_prompt({
            "consent_record_id": "c1",
            "reference_record_id": "e1",
            "threshold": threshold,
        })

def test_prompt_rejects_unbounded_or_path_like_identifiers():
    with pytest.raises(ValueError):
        build_biometric_provenance_prompt({
            "consent_record_id": "c1",
            "reference_record_id": "e1",
            "workflow_id": "/private/biometric/sample.bin",
        })


def test_prompt_rejects_unrecognized_result_state():
    with pytest.raises(ValueError):
        build_biometric_provenance_prompt({
            "consent_record_id": "c1",
            "reference_record_id": "e1",
            "result_status": "IDENTITY_CONFIRMED",
        })
