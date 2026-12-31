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


def test_motion_detector_emits_timestamped_unclassified_regions():
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    from filmtool.surveillance import MotionDetector

    detector = MotionDetector(threshold=10, min_area=4, background_alpha=0.01,
                              morphology_kernel=1)
    baseline = np.zeros((32, 32), dtype=np.uint8)
    assert detector.update(baseline, frame_index=0, pts=0, time_base="1/30") == []
    changed = baseline.copy()
    changed[8:16, 10:18] = 255
    events = detector.update(changed, frame_index=1, pts=1, time_base="1/30")
    assert len(events) == 1
    assert events[0]["review_status"] == "pending"
    assert events[0]["classification"] == "unclassified_motion"
    assert events[0]["bounding_box_xywh"] == [10, 8, 8, 8]


def test_motion_detector_rejects_out_of_order_frames():
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    from filmtool.surveillance import MotionDetector

    detector = MotionDetector(min_area=1)
    frame = np.zeros((8, 8), dtype=np.uint8)
    detector.update(frame, frame_index=2, pts=2, time_base="1/30")
    with pytest.raises(ValueError, match="increasing"):
        detector.update(frame, frame_index=1, pts=1, time_base="1/30")
