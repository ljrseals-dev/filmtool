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
            f"{self.vcodec}|gpu={int(self.gpu_encode)}|"
            f"filters={'cuda' if self.gpu_filters else 'cpu'}|graph=5"
        )


CUDA_DEVICE_ARGS = ["-init_hw_device", "cuda=cu", "-filter_hw_device", "cu"]


def _runs(ffmpeg_bin: str, *args: str) -> bool:
    """Encode one test frame. Listed in the build does not mean usable."""
    cmd = [
        ffmpeg_bin, "-hide_banner", "-v", "error", *args,
        "-frames:v", "1", "-f", "null", "-",
    ]
    try:
        return subprocess.run(cmd, capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _nvenc_works(ffmpeg_bin: str) -> bool:
    return _runs(ffmpeg_bin, "-f", "lavfi", "-i", "color=s=256x256",
                 "-c:v", "h264_nvenc")


def _cuda_scale_works(ffmpeg_bin: str) -> bool:
    return _runs(
        ffmpeg_bin, *CUDA_DEVICE_ARGS, "-f", "lavfi", "-i", "color=s=256x256",
        "-vf", "format=yuv420p,hwupload,scale_cuda=w=128:h=128"
        ":force_original_aspect_ratio=decrease:force_divisible_by=2,"
        "hwdownload,format=yuv420p",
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

        gpu_encode = self.prefer_gpu and _nvenc_works(self.ffmpeg_bin)
        gpu_filters = self.prefer_gpu and _cuda_scale_works(self.ffmpeg_bin)

        notes = []
        if gpu_encode:
            notes.append("NVENC encode")
        if gpu_filters:
            notes.append("CUDA scaling")
        self._caps = RenderCapabilities(
            backend="ffmpeg",
            ffmpeg_version=version,
            gpu_encode=gpu_encode,
            gpu_decode=False,  # decoding is always done on the CPU
            gpu_filters=gpu_filters,
            vcodec="h264_nvenc" if gpu_encode else "libx264",
            notes=", ".join(notes) or "CPU-only",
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
                gpu_scale=caps.gpu_filters,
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
            *(CUDA_DEVICE_ARGS if caps.gpu_filters else []),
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
            tail = (e.stderr or "")[-6000:]
            return StageResult.failed("render", error=tail or str(e))
