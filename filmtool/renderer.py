"""Abstract renderer interface + honest FFmpeg implementation."""
from __future__ import annotations

import shutil
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from .flattener import flatten_timeline
from .stage import StageResult


@dataclass
class RenderCapabilities:
    backend: str
    ffmpeg_version: str = ""
    gpu_encode: bool = False
    gpu_decode: bool = False
    gpu_filters: bool = False
    vcodec: str = "libx264"
    notes: str = ""

    def fingerprint(self) -> str:
        """Identity of the render backend. Include in cache keys."""
        return (
            f"{self.backend}|{self.ffmpeg_version}|"
            f"{self.vcodec}|gpu={int(self.gpu_encode)}|graph=4"
        )


class Renderer(ABC):
    @abstractmethod
    def capabilities(self) -> RenderCapabilities: ...

    @abstractmethod
    def render_part(
        self,
        timeline,
        output_path: Path,
        frame_start: int,
        frame_end: int,
        fps: float,
        width: int,
        height: int,
        project_dir: Path | None = None,
    ) -> StageResult: ...


class FFmpegRenderer(Renderer):
    """Uses NVENC when present, falls back to libx264 and reports the truth."""

    def __init__(self, prefer_gpu: bool = True, ffmpeg_bin: str = "ffmpeg"):
        self.prefer_gpu = prefer_gpu
        self.ffmpeg_bin = ffmpeg_bin
        self._caps: RenderCapabilities | None = None

    def capabilities(self) -> RenderCapabilities:
        if self._caps is not None:
            return self._caps

        if shutil.which(self.ffmpeg_bin) is None:
            self._caps = RenderCapabilities(
                backend="ffmpeg", notes="ffmpeg binary not found"
            )
            return self._caps

        version = subprocess.run(
            [self.ffmpeg_bin, "-hide_banner", "-version"],
            capture_output=True, text=True,
        ).stdout.splitlines()[0]

        encoders = subprocess.run(
            [self.ffmpeg_bin, "-hide_banner", "-encoders"],
            capture_output=True, text=True,
        ).stdout

        gpu_encode = (
            "h264_nvenc" in encoders or "hevc_nvenc" in encoders
        ) and self.prefer_gpu

        # We do NOT implement scale_cuda in this release; report False honestly.
        self._caps = RenderCapabilities(
            backend="ffmpeg",
            ffmpeg_version=version,
            gpu_encode=gpu_encode,
            gpu_decode=gpu_encode,
            gpu_filters=False,
            vcodec="h264_nvenc" if gpu_encode else "libx264",
            notes="NVENC detected" if gpu_encode else "CPU-only",
        )
        return self._caps

    def render_part(
        self,
        timeline,
        output_path: Path,
        frame_start: int,
        frame_end: int,
        fps: float,
        width: int,
        height: int,
        project_dir: Path | None = None,
    ) -> StageResult:
        caps = self.capabilities()
        if not caps.ffmpeg_version:
            return StageResult.failed("render", error=caps.notes)

        try:
            graph = flatten_timeline(
                timeline, fps, width, height,
                start_frame=frame_start,
                end_frame=frame_end,
                project_dir=project_dir,
            )
        except Exception as e:
            return StageResult.failed("render", error=f"flatten failed: {e}")

        vcodec_args = (
            ["-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq"]
            if caps.gpu_encode else
            ["-c:v", "libx264", "-preset", "fast", "-crf", "18"]
        )

        cmd = [
            self.ffmpeg_bin, "-y",
            *graph.input_args(),
            "-filter_complex", graph.filter_complex,
            "-map", graph.video_label,
            "-map", graph.audio_label,
            *vcodec_args,
            "-c:a", "aac", "-b:a", "192k",
            "-r", str(fps),
            "-ss", str(frame_start / fps),
            "-t", str((frame_end - frame_start) / fps),
            "-frames:v", str(frame_end - frame_start),
            str(output_path),
        ]

        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            return StageResult.procedural(
                "render",
                data=output_path,
                frames=frame_end - frame_start,
                vcodec=caps.vcodec,
                fingerprint=caps.fingerprint(),
            )
        except subprocess.CalledProcessError as e:
            tail = (e.stderr or "")[-800:]
            return StageResult.failed("render", error=tail or str(e))
