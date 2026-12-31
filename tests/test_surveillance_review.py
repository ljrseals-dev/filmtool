import pytest

from filmtool.provenance import verify_ledger
from filmtool.surveillance import review_motion_event


def test_review_decision_is_recorded_in_provenance(tmp_path):
    event = {"event_id": "motion-12-1", "frame_sha256": "a" * 64}
    record = review_motion_event(tmp_path, event, decision="needs_context",
                                 reviewer_note="Check adjacent camera view.")
    assert record["event_type"] == "surveillance.review_decision"
    assert record["details"]["human_reviewed"] is True
    assert record["details"]["automated_identity_inference"] is False
    assert verify_ledger(tmp_path)["status"] == "integrity_chain_valid"


def test_review_rejects_unsupported_decision(tmp_path):
    with pytest.raises(ValueError, match="decision"):
        review_motion_event(tmp_path, {"event_id": "e1"}, decision="identify_person")


def test_review_requires_event_identity(tmp_path):
    with pytest.raises(ValueError, match="event_id"):
        review_motion_event(tmp_path, {}, decision="confirm_motion")
