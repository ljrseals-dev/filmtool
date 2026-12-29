"""Tests for caption helpers (no Whisper model required)."""

from __future__ import annotations

from pathlib import Path

from filmtool.captions import segments_to_srt, segments_to_vtt, write_captions


SAMPLE = [
    {"start": 0.0, "end": 1.5, "text": "Hello world"},
    {"start": 1.6, "end": 3.0, "text": "This is a test"},
]


def test_segments_to_srt():
    srt = segments_to_srt(SAMPLE)
    assert "1\n" in srt
    assert "00:00:00,000 --> 00:00:01,500" in srt
    assert "Hello world" in srt
    assert "2\n" in srt
    assert "This is a test" in srt


def test_segments_to_vtt():
    vtt = segments_to_vtt(SAMPLE)
    assert vtt.startswith("WEBVTT")
    assert "00:00:00.000 --> 00:00:01.500" in vtt
    assert "Hello world" in vtt


def test_write_captions_srt(tmp_path: Path):
    out = write_captions(SAMPLE, tmp_path / "caps", fmt="srt")
    assert out.suffix == ".srt"
    text = out.read_text(encoding="utf-8")
    assert "Hello world" in text


def test_write_captions_vtt(tmp_path: Path):
    out = write_captions(SAMPLE, tmp_path / "caps.vtt", fmt="vtt")
    assert out.suffix == ".vtt"
    text = out.read_text(encoding="utf-8")
    assert text.startswith("WEBVTT")
