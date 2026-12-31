"""Video stream inspection and presentation-timestamp-preserving frame extraction."""
from __future__ import annotations

import json
import math
import os
import shutil
import tempfile
import subprocess
from dataclasses import asdict, dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

from .media import sha256_file
from .provenance import append_event
from .project import Project


@dataclass(frozen=True)
class VideoFrame:
    stream_index: int
    frame_index: int
    pts: int
    time_base: str
    timestamp_seconds: float
    duration_pts: int | None
    key_frame: bool
    picture_type: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _run_json(command: list[str], timeout: float) -> dict[str, Any]:
    result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=timeout)
    try:
        value = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("ffprobe returned invalid JSON") from exc
    if not isinstance(value, dict):
        raise ValueError("ffprobe response must be a JSON object")
    return value


def inspect_video(path: str | Path, *, ffprobe: str = "ffprobe", timeout: float = 30.0) -> dict[str, Any]:
    """Return stream/container metadata and preserve stream time bases."""
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be finite and positive")
    binary = shutil.which(ffprobe) if Path(ffprobe).name == ffprobe else ffprobe
    if not binary:
        raise FileNotFoundError(f"ffprobe executable not found: {ffprobe}")
    metadata = _run_json([binary, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(source)], timeout)
    streams = metadata.get("streams")
    if not isinstance(streams, list):
        raise ValueError("ffprobe response has no stream list")
    video_streams = []
    for stream in streams:
        if stream.get("codec_type") != "video":
            continue
        time_base = stream.get("time_base")
        try:
            Fraction(str(time_base))
        except (ValueError, ZeroDivisionError, TypeError):
            raise ValueError(f"video stream {stream.get('index')} has invalid time_base")
        video_streams.append({
            "index": int(stream["index"]), "codec": stream.get("codec_name"),
            "width": stream.get("width"), "height": stream.get("height"),
            "pixel_format": stream.get("pix_fmt"), "frame_rate": stream.get("avg_frame_rate"),
            "nominal_frame_rate": stream.get("r_frame_rate"), "time_base": time_base,
            "sample_aspect_ratio": stream.get("sample_aspect_ratio"),
            "display_aspect_ratio": stream.get("display_aspect_ratio"),
            "color_space": stream.get("color_space"), "color_transfer": stream.get("color_transfer"),
            "color_primaries": stream.get("color_primaries"),
            "rotation": (stream.get("tags") or {}).get("rotate"),
        })
    if not video_streams:
        raise ValueError("media contains no video stream")
    return {"source": str(source), "source_sha256": sha256_file(source),
            "format": metadata.get("format", {}), "streams": streams, "video_streams": video_streams}


def list_video_frames(path: str | Path, *, stream_index: int = 0, ffprobe: str = "ffprobe",
                      timeout: float = 120.0) -> list[VideoFrame]:
    """Enumerate decoded frames in presentation order using exact stream time_base."""
    source = Path(path).expanduser().resolve()
    info = inspect_video(source, ffprobe=ffprobe, timeout=min(timeout, 30.0))
    streams = {item["index"]: item for item in info["video_streams"]}
    if stream_index not in streams:
        raise ValueError(f"stream_index {stream_index} is not a video stream")
    time_base = Fraction(streams[stream_index]["time_base"])
    video_ordinals = sorted(streams)
    ordinal = video_ordinals.index(stream_index)
    binary = shutil.which(ffprobe) if Path(ffprobe).name == ffprobe else ffprobe
    if not binary:
        raise FileNotFoundError(f"ffprobe executable not found: {ffprobe}")
    payload = _run_json([
        binary, "-v", "error", "-select_streams", f"v:{ordinal}", "-show_frames",
        "-show_entries", "frame=pts,best_effort_timestamp,pkt_duration,key_frame,pict_type",
        "-of", "json", str(source),
    ], timeout)
    raw_frames = payload.get("frames")
    if not isinstance(raw_frames, list):
        raise ValueError("ffprobe response has no frame list")
    frames: list[VideoFrame] = []
    for frame_index, item in enumerate(raw_frames):
        raw_pts = item.get("best_effort_timestamp")
        if raw_pts in (None, "N/A"):
            raw_pts = item.get("pts")
        if raw_pts in (None, "N/A"):
            raise ValueError(f"frame {frame_index} has no presentation timestamp")
        pts = int(raw_pts)
        duration = item.get("pkt_duration")
        frames.append(VideoFrame(
            stream_index=stream_index, frame_index=frame_index, pts=pts,
            time_base=str(time_base), timestamp_seconds=float(pts * time_base),
            duration_pts=int(duration) if duration not in (None, "N/A") else None,
            key_frame=bool(int(item.get("key_frame", 0))), picture_type=item.get("pict_type"),
        ))
    return frames


def extract_video_frame(project: Project, media_id: str, frame_index: int, destination: str | Path,
                        *, stream_index: int = 0, ffmpeg: str = "ffmpeg", timeout: float = 60.0,
                        allow_overwrite: bool = False) -> dict[str, Any]:
    """Extract one decoded frame by presentation-order index without modifying source."""
    if media_id not in project.media:
        raise KeyError(f"unknown media ID: {media_id}")
    if isinstance(frame_index, bool) or not isinstance(frame_index, int) or frame_index < 0:
        raise ValueError("frame_index must be a non-negative integer")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be finite and positive")
    entry = project.media[media_id]
    if entry.kind != "video":
        raise ValueError("frame extraction requires a video media entry")
    source = project.resolve_path(entry.path).resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    frames = list_video_frames(source, stream_index=stream_index, timeout=timeout)
    if frame_index >= len(frames):
        raise IndexError(f"frame_index {frame_index} outside 0..{len(frames) - 1}")
    frame = frames[frame_index]
    output = Path(destination).expanduser().resolve()
    if output.exists() and not allow_overwrite:
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    binary = shutil.which(ffmpeg) if Path(ffmpeg).name == ffmpeg else ffmpeg
    if not binary:
        raise FileNotFoundError(f"ffmpeg executable not found: {ffmpeg}")
    select_expr = f"select=eq(n\\,{frame_index})"
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{output.stem}.", suffix=output.suffix or ".png", dir=str(output.parent)
    )
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        command = [binary, "-hide_banner", "-v", "error", "-i", str(source),
                   "-map", f"0:{stream_index}", "-vf", select_expr, "-vsync", "0",
                   "-frames:v", "1", "-f", "image2", str(temporary)]
        subprocess.run(command, capture_output=True, text=True, check=True, timeout=timeout)
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise RuntimeError("FFmpeg completed without producing a frame")
        output_hash = sha256_file(temporary)
        os.replace(temporary, output)
        source_hash = entry.metadata.get("sha256") or sha256_file(source)
        artifact_id = f"{media_id}:frame:{stream_index}:{frame_index}"
        event = append_event(
            project.root, "video.frame_extracted", artifact_id=artifact_id,
            source_sha256=source_hash, output_sha256=output_hash,
            details={"source_media_id": media_id, "source_path": entry.path,
                     "stream_index": stream_index, "frame_index": frame_index,
                     "pts": frame.pts, "time_base": frame.time_base,
                     "timestamp_seconds": frame.timestamp_seconds, "output_path": str(output)},
        )
        return {"artifact_id": artifact_id, "output_path": str(output),
                "output_sha256": output_hash, "frame": frame.to_dict(),
                "provenance_event_hash": event["event_hash"]}
    finally:
        if temporary.exists():
            temporary.unlink()
