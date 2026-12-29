"""Generate low-resolution proxy media for preview playback."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .stage import StageResult


def generate_proxy(
    src: Path,
    dst: Path,
    scale: int = 640,
    fps: float = 24.0,
    ffmpeg_bin: str = "ffmpeg",
) -> StageResult:
    cmd = [
        ffmpeg_bin, "-y",
        "-i", str(src),
        "-vf", f"scale={scale}:-2:flags=lanczos",
        "-r", str(fps),
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-c:a", "aac", "-b:a", "96k",
        str(dst),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        return StageResult.procedural(
            "proxy", data=dst, src=str(src), scale=scale, fps=fps,
        )
    except subprocess.CalledProcessError as e:
        return StageResult.failed(
            "proxy", error=(e.stderr or "")[-500:] or str(e)
        )
