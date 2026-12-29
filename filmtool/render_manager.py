"""
Resumable, hash-verified rendering.

Renders are split into frame-range parts.  On restart a part is reused only
when the render-input hash (timeline JSON hash + fps + resolution + frame
range + backend version) matches.  Completed work is never silently discarded.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from .timeline import timeline_hash


class RenderManager:
    def __init__(self, renderer: Any, cache_dir: Path) -> None:
        self.renderer = renderer
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _part_key(
        self,
        tl_hash: str,
        fps: float,
        w: int,
        h: int,
        start: int,
        end: int,
        backend: str,
    ) -> str:
        payload = json.dumps(
            [tl_hash, fps, w, h, start, end, backend],
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]

    def render_resumable(
        self,
        timeline: Any,
        output: Path,
        fps: float,
        width: int,
        height: int,
        chunk_frames: int = 300,
        *,
        source_media: Path | None = None,
        audio_filter: str | None = None,
    ) -> Path:
        """
        Render *timeline* to *output*, reusing any previously completed parts
        whose content-addressed keys still match.
        """
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)

        tl_hash = timeline_hash(timeline)
        backend = self.renderer.capabilities().backend

        # OTIO Timeline.duration() returns a RationalTime
        try:
            total_frames = int(timeline.duration().to_frames())
        except Exception:
            # Fallback for empty / malformed timelines
            total_frames = 0

        if total_frames <= 0:
            # Demo / empty timeline – produce a short placeholder
            total_frames = int(fps * 2)  # 2 seconds of colour bars

        parts: list[Path] = []
        for start in range(0, total_frames, chunk_frames):
            end = min(start + chunk_frames, total_frames)
            key = self._part_key(tl_hash, fps, width, height, start, end, backend)
            part = self.cache_dir / f"part_{key}.mp4"

            if part.exists() and part.stat().st_size > 0:
                parts.append(part)
                continue

            tmp = part.with_suffix(".tmp.mp4")
            self.renderer.render_part(
                timeline,
                tmp,
                start,
                end,
                fps,
                width,
                height,
                source_media=source_media,
                audio_filter=audio_filter,
            )
            tmp.rename(part)
            parts.append(part)

        if len(parts) == 1:
            # Single part – just copy / rename
            if parts[0] != output:
                import shutil

                shutil.copy2(parts[0], output)
            return output

        # Concatenate with the concat demuxer (stream-copy, no re-encode)
        concat_list = self.cache_dir / f"concat_{tl_hash}.txt"
        # Use absolute paths so FFmpeg can find the files regardless of cwd
        lines = [f"file '{p.resolve()}'" for p in parts]
        concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

        ffmpeg = getattr(self.renderer, "ffmpeg_bin", "ffmpeg")
        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(output),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                f"FFmpeg concat failed (rc={result.returncode}):\n"
                f"{result.stderr or result.stdout}"
            )
        return output

    def clear_cache(self) -> int:
        """Remove all cached parts.  Returns number of files deleted."""
        count = 0
        for p in self.cache_dir.glob("part_*.mp4"):
            p.unlink(missing_ok=True)
            count += 1
        for p in self.cache_dir.glob("concat_*.txt"):
            p.unlink(missing_ok=True)
            count += 1
        return count
