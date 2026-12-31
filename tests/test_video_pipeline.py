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


def test_list_video_frames_uses_best_effort_pts_and_stream_timebase(tmp_path, monkeypatch):
    from filmtool import video

    source = tmp_path / "recording.mp4"
    source.write_bytes(b"fixture")
    calls = []

    def fake_probe(command, timeout):
        calls.append(command)
        if "-show_frames" in command:
            return {"frames": [
                {"pts": "90", "best_effort_timestamp": "100", "pkt_duration": "30",
                 "key_frame": 1, "pict_type": "I"},
                {"pts": "120", "best_effort_timestamp": "130", "pkt_duration": "30",
                 "key_frame": 0, "pict_type": "P"},
            ]}
        return {"streams": [
            {"index": 0, "codec_type": "video", "time_base": "1/30000"},
            {"index": 1, "codec_type": "audio"},
            {"index": 2, "codec_type": "video", "time_base": "1/90000"},
        ], "format": {}}

    monkeypatch.setattr(video, "_run_json", fake_probe)
    monkeypatch.setattr(video.shutil, "which", lambda name: name)
    frames = video.list_video_frames(source, stream_index=2)

    assert len(frames) == 2
    assert frames[0].pts == 100
    assert frames[0].time_base == "1/90000"
    assert frames[0].timestamp_seconds == pytest.approx(100 / 90000)
    assert "-select_streams" in calls[1]
    assert calls[1][calls[1].index("-select_streams") + 1] == "v:1"


def test_inspect_video_rejects_non_video_media(tmp_path, monkeypatch):
    from filmtool import video

    source = tmp_path / "audio.mp4"
    source.write_bytes(b"fixture")
    monkeypatch.setattr(video, "_run_json", lambda command, timeout: {
        "streams": [{"index": 0, "codec_type": "audio"}], "format": {}
    })
    monkeypatch.setattr(video.shutil, "which", lambda name: name)
    with pytest.raises(ValueError, match="no video stream"):
        video.inspect_video(source)


def test_provenance_verification_is_read_only_for_empty_project(tmp_path):
    from filmtool.provenance import verify_ledger

    report = verify_ledger(tmp_path)
    assert report["status"] == "integrity_chain_valid"
    assert not (tmp_path / ".filmtool").exists()
