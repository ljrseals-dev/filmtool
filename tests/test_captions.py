from filmtool.captions import segments_to_srt, segments_to_vtt


def test_srt_basic():
    srt = segments_to_srt([{"start": 0.0, "end": 1.5, "text": "hi"}])
    assert "00:00:00,000 --> 00:00:01,500" in srt
    assert srt.startswith("1\n")


def test_srt_boundary_rollover():
    # 59.9996s must roll to 00:01:00,000 — not 00:00:59,1000
    srt = segments_to_srt([{"start": 59.9996, "end": 61.0, "text": "x"}])
    assert "00:01:00,000" in srt
    assert "1000" not in srt


def test_vtt_header_and_dots():
    vtt = segments_to_vtt([{"start": 0.0, "end": 1.5, "text": "hi"}])
    assert vtt.startswith("WEBVTT")
    assert "00:00:00.000 --> 00:00:01.500" in vtt


def test_vtt_boundary_rollover():
    vtt = segments_to_vtt([{"start": 3599.9996, "end": 3600.0, "text": "x"}])
    assert "01:00:00.000" in vtt
    assert "1000" not in vtt
