"""Offline analysis: scene cuts, tracking hook, caption re-timing."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Protocol

import opentimelineio as otio

from .paths import media_path
from .stage import StageResult


def scene_detect(path: Path, threshold: float = 0.3,
                 ffmpeg_bin: str = "ffmpeg") -> list[float]:
    """Times (seconds) where the picture changes sharply.

    A pixel-difference heuristic (FFmpeg select), not a neural model. It can
    miss soft transitions and flag fast motion.
    """
    if not 0 < threshold < 1:
        raise ValueError("threshold must be between 0 and 1")
    run = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-nostats", "-i", str(path), "-an",
         "-vf", f"select='gt(scene,{threshold})',showinfo", "-f", "null", "-"],
        capture_output=True, text=True, errors="replace",
    )
    if run.returncode != 0:
        raise RuntimeError(run.stderr[-500:])
    return [float(t) for t in
            re.findall(r"Parsed_showinfo.*?pts_time:\s*([0-9.]+)", run.stderr)]


def detect_scenes(path: Path, threshold: float = 0.3) -> StageResult:
    try:
        cuts = scene_detect(path, threshold)
    except FileNotFoundError:
        return StageResult.skipped("scene-detect", reason="ffmpeg not found")
    except (RuntimeError, ValueError) as e:
        return StageResult.failed("scene-detect", error=str(e))
    return StageResult.procedural("scene-detect", data=cuts, threshold=threshold)


class ObjectTracker(Protocol):
    """Implement this to plug in a local tracking model."""

    def track(self, path: Path) -> StageResult: ...


def track_objects(path: Path, tracker: ObjectTracker | None = None) -> StageResult:
    if tracker is None:
        return StageResult.skipped("tracking", reason="no tracker configured")
    try:
        return tracker.track(path)
    except Exception as e:
        return StageResult.failed("tracking", error=str(e))


def retime_captions(segments: list[dict], timeline, source: Path,
                    project_dir: Path | None = None) -> list[dict]:
    """Map captions timed against `source` onto the edited timeline.

    Captions in cut-away material are dropped; ones crossing a cut are
    trimmed or split, and each part keeps the full text.
    """
    target = Path(source).resolve()
    out: set[tuple[float, float, str]] = set()
    for track in timeline.tracks:
        position = 0.0
        for item in track:
            if isinstance(item, otio.schema.Transition):
                continue
            duration = item.duration().to_seconds()
            url = getattr(getattr(item, "media_reference", None),
                          "target_url", None)
            if url and media_path(url, project_dir).resolve() == target:
                rng = item.source_range
                first = rng.start_time.to_seconds() if rng else 0.0
                for seg in segments:
                    start = max(seg["start"], first)
                    end = min(seg["end"], first + duration)
                    if end - start > 0.05:
                        out.add((round(position + start - first, 3),
                                 round(position + end - first, 3), seg["text"]))
            position += duration
    return [{"start": s, "end": e, "text": t} for s, e, t in sorted(out)]
