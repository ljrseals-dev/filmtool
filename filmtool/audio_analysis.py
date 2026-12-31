"""Offline EBU R128 loudness and true-peak analysis using FFmpeg.

This is an analysis pass, not a limiter or loudness-normalizing render. It never
modifies the source media and does not silently substitute guessed measurements.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import re
import shutil
import subprocess


_NUMBER = r"(-inf|[+-]?(?:\d+(?:\.\d*)?|\.\d+))"


@dataclass(frozen=True)
class AudioLoudnessReport:
    integrated_lufs: float
    loudness_range_lu: float
    true_peak_dbfs: float


def _number(value: str) -> float:
    return -math.inf if value == "-inf" else float(value)


def parse_ebur128_summary(stderr: str) -> AudioLoudnessReport:
    """Parse the final EBU R128 summary emitted by FFmpeg's ebur128 filter."""
    integrated = re.findall(r"^\s*I:\s*" + _NUMBER + r"\s+LUFS\s*$", stderr, re.MULTILINE)
    loudness_range = re.findall(r"^\s*LRA:\s*" + _NUMBER + r"\s+LU\s*$", stderr, re.MULTILINE)
    true_peak = re.findall(r"^\s*Peak:\s*" + _NUMBER + r"\s+dBFS\s*$", stderr, re.MULTILINE)
    if not integrated or not loudness_range or not true_peak:
        raise ValueError("FFmpeg output did not contain a complete EBU R128 summary")
    values = (_number(integrated[-1]), _number(loudness_range[-1]), _number(true_peak[-1]))
    if any(math.isnan(value) or value == math.inf for value in values):
        raise ValueError("FFmpeg returned an invalid loudness measurement")
    return AudioLoudnessReport(*values)


def measure_loudness(
    media_path: str | Path,
    *,
    ffmpeg: str = "ffmpeg",
    timeout: float = 120.0,
) -> AudioLoudnessReport:
    """Measure integrated LUFS, LRA and true peak without changing the input."""
    source = Path(media_path)
    if not source.is_file():
        raise FileNotFoundError(source)
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a positive finite number")
    executable = shutil.which(ffmpeg)
    if executable is None:
        raise FileNotFoundError(f"FFmpeg executable not found: {ffmpeg}")
    command = [
        executable, "-hide_banner", "-nostats", "-i", str(source),
        "-vn", "-af", "ebur128=peak=true", "-f", "null", "-",
    ]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"audio loudness analysis timed out after {timeout:g}s") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "no FFmpeg diagnostic").strip()
        raise RuntimeError(f"FFmpeg loudness analysis failed: {detail[-2000:]}")
    return parse_ebur128_summary(result.stderr)
