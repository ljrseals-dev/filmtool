"""Abstract renderer interface + capability-probed FFmpeg implementation.

Hardware is selected only after an actual one-frame encode succeeds. The
software encoder remains the portable fallback; CUDA scaling is an independent
capability and is never inferred from the presence of an NVIDIA encoder.
"""
from __future__ import annotations

import shutil
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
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
    encoder_backend: str = "cpu"
    available_encoders: tuple[str, ...] = field(default_factory=tuple)

    def fingerprint(self) -> str:
        """Identity of the selected render path. Include it in cache keys."""
        return (
            f"{self.backend}|{self.ffmpeg_version}|{self.vcodec}|"
            f"encoder={self.encoder_backend}|gpu={int(self.gpu_encode)}|"
            f"filters={'cuda' if self.gpu_filters else 'cpu'}|graph=6"
        )


CUDA_DEVICE_ARGS = ["-init_hw_device", "cuda=cu", "-filter_hw_device", "cu"]
VAAPI_DEVICE = "/dev/dri/renderD128"


def _runs(ffmpeg_bin: str, *args: str) -> bool:
    """Run a bounded one-frame smoke test; build-time listing is insufficient."""
    cmd = [
        ffmpeg_bin, "-hide_banner", "-v", "error", *args,
        "-frames:v", "1", "-f", "null", "-",
    ]
    try:
        return subprocess.run(
            cmd, capture_output=True, timeout=15
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _listed_encoders(ffmpeg_bin: str) -> set[str]:
    """Return encoder names compiled into this FFmpeg binary."""
    try:
        result = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-encoders"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return set()
    if result.returncode != 0:
        return set()
    names: set[str] = set()
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) >= 2 and len(fields[0]) == 6 and "V" in fields[0]:
            names.add(fields[1])
    return names


def _encoder_works(
    ffmpeg_bin: str,
    codec: str,
    device_args: tuple[str, ...] = (),
    filter_args: tuple[str, ...] = (),
) -> bool:
    if codec not in _listed_encoders(ffmpeg_bin):
        return False
    return _runs(
        ffmpeg_bin, *device_args, "-f", "lavfi", "-i",
        "color=c=black:s=256x256:r=1", *filter_args, "-c:v", codec,
    )


def _nvenc_works(ffmpeg_bin: str) -> bool:
    return _encoder_works(ffmpeg_bin, "h264_nvenc")


def _qsv_works(ffmpeg_bin: str) -> bool:
    return _encoder_works(
        ffmpeg_bin, "h264_qsv",
        device_args=("-init_hw_device", "qsv=hw", "-filter_hw_device", "hw"),
        filter_args=("-vf", "format=nv12,hwupload=extra_hw_frames=64"),
    )


def _amf_works(ffmpeg_bin: str) -> bool:
    return _encoder_works(ffmpeg_bin, "h264_amf")


def _videotoolbox_works(ffmpeg_bin: str) -> bool:
    return _encoder_works(ffmpeg_bin, "h264_videotoolbox")


def _vaapi_works(ffmpeg_bin: str) -> bool:
    if not Path(VAAPI_DEVICE).exists():
        return False
    return _encoder_works(
        ffmpeg_bin, "h264_vaapi",
        device_args=("-vaapi_device", VAAPI_DEVICE),
        filter_args=("-vf", "format=nv12,hwupload"),
    )


def _cuda_scale_works(ffmpeg_bin: str) -> bool:
    return _runs(
        ffmpeg_bin, "-init_hw_device", "cuda=cu", "-filter_hw_device", "cu",
        "-f", "lavfi", "-i", "color=s=256x256", "-vf",
        "format=yuv420p,hwupload,scale_cuda=w=128:h=128"
        ":force_original_aspect_ratio=decrease:force_divisible_by=2,"
        "hwdownload,format=yuv420p",
    )


def _encoder_device_args(codec: str) -> list[str]:
    if codec == "h264_qsv":
        return ["-init_hw_device", "qsv=hw", "-filter_hw_device", "hw"]
    if codec == "h264_vaapi":
        return ["-vaapi_device", VAAPI_DEVICE]
    return []


def _encoder_filter(codec: str) -> str:
    """Filter the CPU-produced complex-graph output into hardware frames."""
    if codec == "h264_qsv":
        return "format=nv12,hwupload=extra_hw_frames=64"
    if codec == "h264_vaapi":
        return "format=nv12,hwupload"
    return ""


def _encoder_args(codec: str) -> list[str]:
    """Return codec-specific output options; upload filters are graph nodes."""
    if codec == "h264_nvenc":
        return ["-c:v", codec, "-preset", "p7", "-tune", "hq"]
    if codec in ("h264_qsv", "h264_vaapi", "h264_amf"):
        return ["-c:v", codec]
    if codec == "h264_videotoolbox":
        return ["-c:v", codec, "-q:v", "65"]
    return ["-c:v", "libx264", "-preset", "fast", "-crf", "18"]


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
    """Probe portable hardware encoders and retain a deterministic CPU fallback."""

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

        try:
            version_result = subprocess.run(
                [self.ffmpeg_bin, "-hide_banner", "-version"],
                capture_output=True, text=True, timeout=10,
            )
            version = (
                version_result.stdout.splitlines()[0]
                if version_result.returncode == 0 and version_result.stdout
                else ""
            )
        except (OSError, subprocess.TimeoutExpired):
            version = ""

        if not version:
            self._caps = RenderCapabilities(
                backend="ffmpeg", notes="FFmpeg version probe failed"
            )
            return self._caps

        working: list[tuple[str, str]] = []
        if self.prefer_gpu:
            probes = (
                ("h264_nvenc", _nvenc_works, "nvenc"),
                ("h264_qsv", _qsv_works, "qsv"),
                ("h264_amf", _amf_works, "amf"),
                ("h264_videotoolbox", _videotoolbox_works, "videotoolbox"),
                ("h264_vaapi", _vaapi_works, "vaapi"),
            )
            for codec, probe, backend in probes:
                if probe(self.ffmpeg_bin):
                    working.append((codec, backend))

        selected_codec, selected_backend = (
            working[0] if working else ("libx264", "cpu")
        )
        # CUDA scaling currently shares the CUDA device with NVENC. Do not
        # combine unrelated hardware devices in one FFmpeg filter graph.
        gpu_filters = (
            self.prefer_gpu and selected_codec == "h264_nvenc"
            and _cuda_scale_works(self.ffmpeg_bin)
        )
        notes = []
        if working:
            notes.append("working hardware encoder: " + selected_codec)
        if gpu_filters:
            notes.append("CUDA scaling")
        if not working and not gpu_filters:
            notes.append("CPU encoding and software filters")
        self._caps = RenderCapabilities(
            backend="ffmpeg",
            ffmpeg_version=version,
            gpu_encode=bool(working),
            gpu_decode=False,
            gpu_filters=gpu_filters,
            vcodec=selected_codec,
            notes="; ".join(notes),
            encoder_backend=selected_backend,
            available_encoders=tuple(codec for codec, _ in working),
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

        attempts = [(caps.vcodec, caps.gpu_filters)]
        if caps.vcodec != "libx264" or caps.gpu_filters:
            attempts.append(("libx264", False))

        errors: list[str] = []
        for index, (codec, use_cuda_filters) in enumerate(attempts):
            try:
                graph = flatten_timeline(
                    timeline, fps, width, height,
                    start_frame=frame_start,
                    end_frame=frame_end,
                    project_dir=project_dir,
                    gpu_scale=use_cuda_filters,
                )
            except Exception as e:
                return StageResult.failed("render", error=f"flatten failed: {e}")

            filter_complex = graph.filter_complex
            video_label = graph.video_label
            upload_filter = _encoder_filter(codec)
            if upload_filter:
                uploaded_label = f"[filmtool_hw_{index}]"
                filter_complex += f";{video_label}{upload_filter}{uploaded_label}"
                video_label = uploaded_label

            cmd = [
                self.ffmpeg_bin, "-y",
                *(CUDA_DEVICE_ARGS if use_cuda_filters else []),
                *_encoder_device_args(codec),
                *graph.input_args(),
                "-filter_complex", filter_complex,
                "-map", video_label,
                "-map", graph.audio_label,
                *_encoder_args(codec),
                "-c:a", "aac", "-b:a", "192k",
                "-r", str(fps),
                "-ss", str(frame_start / fps),
                "-t", str((frame_end - frame_start) / fps),
                "-frames:v", str(frame_end - frame_start),
                str(output_path),
            ]
            try:
                subprocess.run(
                    cmd, check=True, capture_output=True, text=True
                )
                return StageResult.procedural(
                    "render",
                    data=output_path,
                    frames=frame_end - frame_start,
                    vcodec=codec,
                    requested_vcodec=caps.vcodec,
                    encoder_backend=("cpu" if codec == "libx264" else caps.encoder_backend),
                    fingerprint=caps.fingerprint(),
                    hardware_fallback=bool(index),
                )
            except (subprocess.CalledProcessError, OSError) as e:
                detail = (getattr(e, "stderr", "") or "")[-6000:] or str(e)
                errors.append(f"{codec} (CUDA filters={use_cuda_filters}): {detail}")
                Path(output_path).unlink(missing_ok=True)

        return StageResult.failed("render", error="; ".join(errors))
