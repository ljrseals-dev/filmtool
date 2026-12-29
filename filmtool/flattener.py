"""OTIO timeline → FFmpeg filter_complex flattener (multi-clip, with gaps)."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import opentimelineio as otio

_probe_cache: dict[str, bool] = {}


@dataclass
class InputSpec:
    kind: str      # "file" or "lavfi"
    value: str


@dataclass
class FilterGraph:
    inputs: list[InputSpec] = field(default_factory=list)
    filter_complex: str = ""
    video_label: str = "[vout]"
    audio_label: str = "[aout]"

    def input_args(self) -> list[str]:
        args: list[str] = []
        for inp in self.inputs:
            if inp.kind == "lavfi":
                args.extend(["-f", "lavfi", "-i", inp.value])
            else:
                args.extend(["-i", inp.value])
        return args


def _probe_audio(path: str) -> bool:
    """Best-effort probe: does `path` contain an audio stream?"""
    if path in _probe_cache:
        return _probe_cache[path]
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error",
             "-select_streams", "a",
             "-show_entries", "stream=codec_type",
             "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=5,
        )
        result = "audio" in r.stdout
    except Exception:
        result = True  # assume yes; concat will surface real errors
    _probe_cache[path] = result
    return result


def flatten_timeline(
    tl: otio.schema.Timeline,
    fps: float,
    width: int,
    height: int,
    start_frame: int = 0,
    end_frame: int | None = None,
    project_dir: Path | None = None,
) -> FilterGraph:
    """Build a filter_complex that renders the timeline to one stream pair.

    Limitations (documented, not silent):
      - Only the first video track is rendered.
      - Video-only clips are supported via anullsrc fallback.
      - Transitions are not yet flattened (clips are hard-cut concatenated).
    """
    graph = FilterGraph()
    filter_parts: list[str] = []
    video_segments: list[str] = []
    audio_segments: list[str] = []
    input_idx = 0

    for track in tl.tracks:
        if track.kind != otio.schema.TrackKind.Video:
            continue
        for child in track:
            if isinstance(child, otio.schema.Gap):
                dur = child.duration().to_seconds()
                # Video: black source
                graph.inputs.append(InputSpec(
                    "lavfi",
                    f"color=c=black:s={width}x{height}:d={dur}:r={fps}"
                ))
                filter_parts.append(f"[{input_idx}:v]null[vseg{input_idx}]")
                video_segments.append(f"[vseg{input_idx}]")
                # Audio: silence
                graph.inputs.append(InputSpec(
                    "lavfi",
                    f"anullsrc=r=48000:cl=stereo:d={dur}"
                ))
                filter_parts.append(f"[{input_idx + 1}:a]anull[aseg{input_idx}]")
                audio_segments.append(f"[aseg{input_idx}]")
                input_idx += 2

            elif isinstance(child, otio.schema.Clip):
                ref = child.media_reference
                if ref is None or not hasattr(ref, "target_url"):
                    raise ValueError(f"clip {child.name!r} has no external target_url")
                url = ref.target_url
                if project_dir and not Path(url).is_absolute():
                    url = str(project_dir / url)

                src_range = child.source_range
                src_start = (
                    src_range.start_time.to_seconds() if src_range else 0.0
                )
                dur = src_range.duration.to_seconds() if src_range else 1.0

                # Video input
                graph.inputs.append(InputSpec("file", url))
                v_idx = input_idx
                filter_parts.append(
                    f"[{v_idx}:v]"
                    f"trim=start={src_start}:duration={dur},"
                    f"setpts=PTS-STARTPTS,"
                    f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
                    f"fps={fps},format=yuv420p"
                    f"[vseg{v_idx}]"
                )
                video_segments.append(f"[vseg{v_idx}]")
                input_idx += 1

                # Audio: use clip's stream, or fall back to silence
                if _probe_audio(url):
                    filter_parts.append(
                        f"[{v_idx}:a]"
                        f"atrim=start={src_start}:duration={dur},"
                        f"asetpts=PTS-STARTPTS,"
                        f"aresample=48000,"
                        f"aformat=sample_fmts=fltp:channel_layouts=stereo"
                        f"[aseg{v_idx}]"
                    )
                    audio_segments.append(f"[aseg{v_idx}]")
                else:
                    graph.inputs.append(InputSpec(
                        "lavfi", f"anullsrc=r=48000:cl=stereo:d={dur}"
                    ))
                    filter_parts.append(
                        f"[{input_idx}:a]anull[aseg{v_idx}]"
                    )
                    audio_segments.append(f"[aseg{v_idx}]")
                    input_idx += 1

    n = len(video_segments)
    if n == 0:
        raise ValueError("Timeline has no renderable content")

    filter_parts.append(
        "".join(video_segments) + f"concat=n={n}:v=1:a=0[vout]"
    )
    filter_parts.append(
        "".join(audio_segments) + f"concat=n={n}:v=0:a=1[aout]"
    )

    graph.filter_complex = ";".join(filter_parts)
    return graph
