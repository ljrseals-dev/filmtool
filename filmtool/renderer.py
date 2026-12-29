"""
Abstract Renderer interface + concrete FFmpeg backend.

The renderer never owns the timeline.  It receives an OTIO Timeline (or a
flattened description of it) and produces media for a requested frame range.
GPU encode/decode/filter availability is probed at runtime and reported
honestly.
"""

from __future__ import annotations

import shutil
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class RenderCapabilities:
    """Honest report of what a backend can actually do on this machine."""

    backend: str
    gpu_encode: bool = False
    gpu_decode: bool = False
    gpu_filters: bool = False
    notes: str = ""


@dataclass
class StageResult:
    """Structured result for every pipeline stage (honest capability reporting)."""

    status: str  # executed_procedurally | executed_neurally | skipped_with_reason | failed_with_error
    message: str = ""
    data: dict[str, Any] | None = None


class Renderer(ABC):
    """Abstract rendering backend."""

    @abstractmethod
    def capabilities(self) -> RenderCapabilities: ...

    @abstractmethod
    def render_part(
        self,
        timeline: Any,
        output_path: Path,
        frame_start: int,
        frame_end: int,
        fps: float,
        width: int,
        height: int,
        *,
        source_media: Path | None = None,
        audio_filter: str | None = None,
    ) -> Path: ...


class FFmpegRenderer(Renderer):
    """
    Reference backend using FFmpeg.

    Probes for NVENC / CUDA filters and falls back to CPU with an explicit
    capability report.  The full OTIO → filter-graph flattening is left as
    an extension point; the skeleton correctly handles single-clip slices
    and demonstrates the GPU/CPU decision path.
    """

    def __init__(
        self,
        prefer_gpu: bool = True,
        ffmpeg_bin: str | None = None,
    ) -> None:
        self.prefer_gpu = prefer_gpu
        self.ffmpeg_bin = ffmpeg_bin or shutil.which("ffmpeg") or "ffmpeg"
        self._caps: RenderCapabilities | None = None

    def capabilities(self) -> RenderCapabilities:
        if self._caps is not None:
            return self._caps

        try:
            encoders = subprocess.run(
                [self.ffmpeg_bin, "-hide_banner", "-encoders"],
                capture_output=True,
                text=True,
                timeout=10,
            ).stdout
            filters = subprocess.run(
                [self.ffmpeg_bin, "-hide_banner", "-filters"],
                capture_output=True,
                text=True,
                timeout=10,
            ).stdout
        except (OSError, subprocess.TimeoutExpired) as exc:
            self._caps = RenderCapabilities(
                backend="ffmpeg",
                notes=f"FFmpeg probe failed: {exc}",
            )
            return self._caps

        gpu_encode = "h264_nvenc" in encoders or "hevc_nvenc" in encoders
        gpu_filters = "scale_cuda" in filters or "tonemap_cuda" in filters
        # Many builds expose nvdec for decode; treat presence of nvenc as proxy
        gpu_decode = gpu_encode

        use_gpu = self.prefer_gpu and gpu_encode
        self._caps = RenderCapabilities(
            backend="ffmpeg",
            gpu_encode=use_gpu,
            gpu_decode=use_gpu and gpu_decode,
            gpu_filters=use_gpu and gpu_filters,
            notes=(
                "NVENC/CUDA detected and preferred"
                if use_gpu
                else (
                    "NVENC available but prefer_gpu=False"
                    if gpu_encode
                    else "CPU-only fallback (no NVENC)"
                )
            ),
        )
        return self._caps

    def render_part(
        self,
        timeline: Any,
        output_path: Path,
        frame_start: int,
        frame_end: int,
        fps: float,
        width: int,
        height: int,
        *,
        source_media: Path | None = None,
        audio_filter: str | None = None,
    ) -> Path:
        """
        Render a contiguous frame range.

        Parameters
        ----------
        timeline :
            OTIO Timeline (used for metadata; full flattening is an extension).
        output_path :
            Destination file for this part.
        frame_start, frame_end :
            Inclusive-exclusive frame indices.
        fps, width, height :
            Output parameters.
        source_media :
            Optional concrete media file.  When omitted a colour-bar
            placeholder is generated so the pipeline remains testable
            without real assets.
        audio_filter :
            Pre-compiled FFmpeg ``-af`` string (from AudioChain).
        """
        caps = self.capabilities()
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        start_sec = frame_start / fps
        duration_sec = (frame_end - frame_start) / fps

        if caps.gpu_encode:
            vcodec = ["-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq"]
            # scale_cuda requires hwupload; keep it simple for the skeleton
            vf = f"scale={width}:{height}"
        else:
            vcodec = ["-c:v", "libx264", "-preset", "fast", "-crf", "18"]
            vf = f"scale={width}:{height}"

        cmd: list[str] = [self.ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]

        if source_media and Path(source_media).exists():
            cmd += [
                "-ss",
                f"{start_sec:.6f}",
                "-t",
                f"{duration_sec:.6f}",
                "-i",
                str(source_media),
            ]
        else:
            # Procedural colour bars / sine tone so unit tests need no media
            cmd += [
                "-f",
                "lavfi",
                "-i",
                f"color=c=blue:s={width}x{height}:d={duration_sec:.6f}:r={fps}",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:duration={duration_sec:.6f}",
            ]

        cmd += ["-vf", vf, *vcodec, "-r", str(fps)]

        if audio_filter:
            cmd += ["-af", audio_filter]
        else:
            cmd += ["-c:a", "aac", "-b:a", "192k"]

        cmd.append(str(output_path))

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                f"FFmpeg render_part failed (rc={result.returncode}):\n"
                f"{result.stderr or result.stdout}"
            )
        return output_path
