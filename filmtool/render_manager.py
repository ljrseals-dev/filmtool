"""Resumable, content-addressed render manager."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from .stage import StageResult


class RenderManager:
    def __init__(self, renderer, cache_dir: Path):
        self.renderer = renderer
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _part_key(
        self,
        tl_hash: str,
        fps: float,
        w: int,
        h: int,
        start: int,
        end: int,
        fingerprint: str,
    ) -> str:
        payload = json.dumps(
            [tl_hash, fps, w, h, start, end, fingerprint], sort_keys=True
        )
        return hashlib.sha256(payload.encode()).hexdigest()[:24]

    def render_resumable(
        self,
        timeline,
        output: Path,
        fps: float,
        width: int,
        height: int,
        chunk_frames: int = 300,
        allow_placeholder: bool = False,
        project_dir: Path | None = None,
    ) -> StageResult:
        from .timeline import timeline_duration_seconds, timeline_hash

        tl_hash = timeline_hash(timeline)
        caps = self.renderer.capabilities()
        fingerprint = caps.fingerprint()

        total_secs = timeline_duration_seconds(timeline)
        total_frames = int(round(total_secs * fps))

        if total_frames <= 0:
            if not allow_placeholder:
                return StageResult.failed(
                    "render",
                    error="timeline has no duration (pass allow_placeholder=True to render 2s of black)",
                )
            total_frames = int(round(fps * 2))

        parts: list[Path] = []
        for start in range(0, total_frames, chunk_frames):
            end = min(start + chunk_frames, total_frames)
            key = self._part_key(
                tl_hash, fps, width, height, start, end, fingerprint
            )
            part = self.cache_dir / f"part_{key}.mp4"
            if part.exists() and part.stat().st_size > 0:
                parts.append(part)
                continue

            tmp = part.with_suffix(".tmp.mp4")
            result = self.renderer.render_part(
                timeline, tmp, start, end, fps, width, height,
                project_dir=project_dir,
            )
            if not result.ok:
                tmp.unlink(missing_ok=True)
                return StageResult.failed(
                    "render",
                    error=f"part {start}-{end} failed: {result.error}",
                )
            tmp.rename(part)
            parts.append(part)

        if len(parts) == 1:
            shutil.copy2(parts[0], output)
        else:
            concat_list = (
                self.cache_dir
                / f"concat_{tl_hash}_{fingerprint.replace('|', '_')}.txt"
            )
            concat_list.write_text(
                "\n".join(f"file '{p.resolve()}'" for p in parts)
            )
            cmd = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0",
                "-i", str(concat_list),
                "-c", "copy",
                str(output),
            ]
            try:
                subprocess.run(cmd, check=True, capture_output=True, text=True)
            except subprocess.CalledProcessError as e:
                return StageResult.failed(
                    "concat",
                    error=(e.stderr or "")[-800:] or str(e),
                )

        return StageResult.procedural(
            "render",
            data=output,
            frames=total_frames,
            parts=len(parts),
            fingerprint=fingerprint,
        )
