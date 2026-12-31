from __future__ import annotations

import json

import pytest

from filmtool.provenance import append_event, verify_ledger
from filmtool.video import VideoFrame


def test_video_frame_retains_exact_pts_and_time_base():
    frame = VideoFrame(2, 7, 9009, "1/90000", 0.1001, 3003, False, "B")
    assert frame.to_dict()["pts"] == 9009
    assert frame.to_dict()["time_base"] == "1/90000"
    assert frame.timestamp_seconds == pytest.approx(0.1001)


def test_provenance_events_form_valid_append_only_chain(tmp_path):
    first = append_event(tmp_path, "media.imported", artifact_id="camera-a",
                         source_sha256="a" * 64, details={"frame_order": "source"})
    second = append_event(tmp_path, "video.frame_extracted", artifact_id="camera-a:frame:0:4",
                          source_sha256="a" * 64, output_sha256="b" * 64,
                          details={"pts": 4004, "time_base": "1/30000"})
    assert second["previous_event_hash"] == first["event_hash"]
    report = verify_ledger(tmp_path)
    assert report["status"] == "integrity_chain_valid"
    assert report["verified_events"] == 2


def test_provenance_tampering_fails_closed(tmp_path):
    append_event(tmp_path, "media.imported", artifact_id="clip")
    ledger = tmp_path / ".filmtool" / "provenance.jsonl"
    event = json.loads(ledger.read_text().splitlines()[0])
    event["artifact_id"] = "rewritten"
    ledger.write_text(json.dumps(event) + "\n")
    report = verify_ledger(tmp_path)
    assert report["status"] == "INSUFFICIENT_EVIDENCE"
    with pytest.raises(ValueError, match="refusing to extend invalid"):
        append_event(tmp_path, "later", artifact_id="clip")


def test_provenance_rejects_invalid_digest(tmp_path):
    with pytest.raises(ValueError, match="SHA-256"):
        append_event(tmp_path, "media.imported", artifact_id="clip", source_sha256="bad")
