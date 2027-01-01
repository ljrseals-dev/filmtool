"""Resumable, content-addressed render manager."""
from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import uuid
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
        allow_overwrite: bool = False,
        cancel_event=None,
    ) -> StageResult:
        """Render in resumable chunks.

        Cancellation is cooperative at chunk boundaries. A currently executing
        renderer call is not forcibly terminated; callers can set an Event to
        prevent the next chunk or final assembly from starting.
        """
        from .timeline import timeline_duration_seconds, timeline_hash

        if type(allow_overwrite) is not bool:
            return StageResult.failed("render", error="allow_overwrite must be a boolean")
        if cancel_event is not None and not callable(getattr(cancel_event, "is_set", None)):
            return StageResult.failed("render", error="cancel_event must provide is_set()")
        output = Path(output)
        if output.exists() or output.is_symlink():
            if not allow_overwrite:
                return StageResult.failed(
                    "render", error=f"output already exists; explicit allow_overwrite=True is required: {output}"
                )
            if output.is_dir() and not output.is_symlink():
                return StageResult.failed("render", error=f"output path is a directory: {output}")
        if isinstance(fps, bool):
            return StageResult.failed("render", error="fps must be a finite positive number")
        try:
            fps_value = float(fps)
        except (TypeError, ValueError, OverflowError):
            return StageResult.failed("render", error="fps must be a finite positive number")
        if not math.isfinite(fps_value) or fps_value <= 0:
            return StageResult.failed("render", error="fps must be a finite positive number")
        if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
            return StageResult.failed("render", error="width and height must be positive integers")
        if type(chunk_frames) is not int or chunk_frames <= 0:
            return StageResult.failed("render", error="chunk_frames must be a positive integer")

        if cancel_event is not None and cancel_event.is_set():
            return StageResult.skipped("render", reason="cancelled before rendering")

        temporary_output: Path | None = None
        concat_list: Path | None = None
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            temporary_output = output.with_name(
                f".{output.stem}.{uuid.uuid4().hex}.tmp{output.suffix}"
            )
            tl_hash = timeline_hash(timeline)
            caps = self.renderer.capabilities()
            fingerprint = caps.fingerprint()
            total_secs = timeline_duration_seconds(timeline)
            if not math.isfinite(float(total_secs)) or total_secs < 0:
                raise ValueError("timeline duration must be finite and non-negative")
            total_frames = int(round(total_secs * fps_value))

            if total_frames <= 0:
                if not allow_placeholder:
                    return StageResult.failed(
                        "render",
                        error="timeline has no duration (pass allow_placeholder=True to render 2s of black)",
                    )
                total_frames = int(round(fps_value * 2))

            parts: list[Path] = []
            for start in range(0, total_frames, chunk_frames):
                if cancel_event is not None and cancel_event.is_set():
                    return StageResult.skipped("render", reason="cancelled at a chunk boundary")
                end = min(start + chunk_frames, total_frames)
                key = self._part_key(
                    tl_hash, fps_value, width, height, start, end, fingerprint
                )
                part = self.cache_dir / f"part_{key}.mp4"
                if part.exists() and part.stat().st_size > 0:
                    parts.append(part)
                    continue

                # Per-invocation temp names prevent concurrent renders of the
                # same cache key from writing into one shared temporary file.
                tmp = part.with_name(f".{part.stem}.{uuid.uuid4().hex}.tmp.mp4")
                try:
                    result = self.renderer.render_part(
                        timeline, tmp, start, end, fps_value, width, height,
                        project_dir=project_dir,
                    )
                    if not result.ok:
                        return StageResult.failed(
                            "render",
                            error=f"part {start}-{end} failed: {result.error}",
                        )
                    if not tmp.is_file() or tmp.stat().st_size <= 0:
                        raise OSError("renderer returned success without a non-empty part file")
                    os.replace(tmp, part)
                    parts.append(part)
                except Exception as exc:
                    detail = str(exc) or exc.__class__.__name__
                    return StageResult.failed(
                        "render", error=f"part {start}-{end} failed: {detail}"
                    )
                finally:
                    try:
                        tmp.unlink(missing_ok=True)
                    except OSError:
                        pass

            if cancel_event is not None and cancel_event.is_set():
                return StageResult.skipped("render", reason="cancelled before final assembly")

            if len(parts) == 1:
                shutil.copy2(parts[0], temporary_output)
            else:
                # Unique manifests avoid races when identical timelines are
                # exported concurrently to different destinations.
                concat_list = self.cache_dir / f"concat_{uuid.uuid4().hex}.txt"
                concat_lines = []
                for part in parts:
                    resolved = str(part.resolve())
                    if "\n" in resolved or "\r" in resolved:
                        raise ValueError("media cache path contains a line break")
                    escaped = resolved.replace("\\", "\\\\").replace("'", "'\\''")
                    concat_lines.append(f"file '{escaped}'")
                concat_list.write_text("\n".join(concat_lines), encoding="utf-8")
                ffmpeg_bin = getattr(self.renderer, "ffmpeg_bin", "ffmpeg")
                cmd = [
                    ffmpeg_bin, "-n",
                    "-f", "concat", "-safe", "0",
                    "-i", str(concat_list),
                    "-c", "copy",
                    str(temporary_output),
                ]
                subprocess.run(
                    cmd, check=True, capture_output=True, text=True, timeout=1800
                )

            if not temporary_output.is_file() or temporary_output.stat().st_size <= 0:
                raise OSError("renderer did not produce a non-empty temporary output")
            if allow_overwrite:
                os.replace(temporary_output, output)
                temporary_output = None
            else:
                # Hard-link creation is atomic and fails if another process
                # created the destination after the initial existence check.
                os.link(temporary_output, output)
            return StageResult.procedural(
                "render",
                data=output,
                frames=total_frames,
                parts=len(parts),
                fingerprint=fingerprint,
            )
        except (OSError, ValueError, subprocess.SubprocessError, TypeError, OverflowError) as exc:
            detail = getattr(exc, "stderr", "") or ""
            if isinstance(detail, bytes):
                detail = detail.decode("utf-8", errors="replace")
            detail = detail[-800:] if detail else str(exc)
            return StageResult.failed("render", error=detail or str(exc))
        except Exception as exc:
            return StageResult.failed("render", error=f"render pipeline failed: {exc}")
        finally:
            for temporary in (temporary_output, concat_list):
                if temporary is not None:
                    try:
                        temporary.unlink(missing_ok=True)
                    except OSError:
                        pass
