import math
import shutil
import subprocess

import pytest

from filmtool.audio_analysis import AudioLoudnessReport, measure_loudness, parse_ebur128_summary


SUMMARY = """
[Parsed_ebur128_0] Summary:
  Integrated loudness:
    I:         -18.4 LUFS
    Threshold: -28.4 LUFS
  Loudness range:
    LRA:         2.1 LU
    LRA low:   -19.2 LUFS
    LRA high:  -16.0 LUFS
  True peak:
    Peak:        -1.3 dBFS
"""


def test_parse_ebur128_summary():
    report = parse_ebur128_summary(SUMMARY)
    assert report == AudioLoudnessReport(-18.4, 2.1, -1.3)


def test_parser_uses_final_summary_and_accepts_silence():
    text = SUMMARY + """
  I: -inf LUFS
  LRA: -inf LU
  Peak: -inf dBFS
"""
    report = parse_ebur128_summary(text)
    assert report.integrated_lufs == -math.inf
    assert report.loudness_range_lu == -math.inf
    assert report.true_peak_dbfs == -math.inf


def test_parser_rejects_incomplete_output():
    with pytest.raises(ValueError, match="complete EBU R128"):
        parse_ebur128_summary("conversion finished")


def test_measure_loudness_rejects_missing_source(tmp_path):
    with pytest.raises(FileNotFoundError):
        measure_loudness(tmp_path / "missing.wav")


def test_measure_loudness_rejects_invalid_timeout(tmp_path):
    source = tmp_path / "exists.wav"
    source.write_bytes(b"fixture")
    with pytest.raises(ValueError, match="timeout"):
        measure_loudness(source, timeout=0)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_measure_loudness_on_generated_tone(tmp_path):
    source = tmp_path / "tone.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=3", "-c:a", "pcm_s16le", str(source)],
        check=True,
    )
    report = measure_loudness(source)
    assert math.isfinite(report.integrated_lufs)
    assert math.isfinite(report.true_peak_dbfs)
    assert report.true_peak_dbfs < 0
