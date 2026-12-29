"""OTIO timeline → FFmpeg filter_complex flattener.

Supports:
  - Multiple video tracks (composited bottom → top with overlay)
  - Gaps → black + silence
  - Hard cuts between clips
  - SMPTE_Dissolve between two items (clip or gap) via xfade + acrossfade,
    preserving timeline duration. Missing handles repeat the edge frame.
  - Upper tracks are transparent in gaps and letterbox areas

Limitations (documented, not silent):
  - Other transition types, and transitions at a track start/end, are hard cuts.
  - Per-frame keyframed effects are not yet injected (see M3).
  - Only audio embedded in video-track clips is mixed; dedicated audio
    tracks are not rendered yet (see M4).
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import opentimelineio as otio

from .effects import evaluate_effects

_probe_cache: dict[str, bool] = {}


@dataclass
class InputSpec:
    kind: str  # "file" or "lavfi"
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
            [
                "ffprobe", "-v", "error",
                "-select_streams", "a",
                "-show_entries", "stream=codec_type",
                "-of", "csv=p=0", path,
            ],
            capture_output=True, text=True, timeout=5,
        )
        result = "audio" in r.stdout
    except Exception:
        result = True
    _probe_cache[path] = result
    return result


def _is_dissolve(transition: otio.schema.Transition) -> bool:
    name = (transition.transition_type or "").lower()
    return name == "" or "dissolve" in name


@dataclass
class _Segment:
    item: Any  # Clip or Gap
    dur: float
    head: float = 0.0  # extra lead-in used by an incoming dissolve
    tail: float = 0.0  # extra run-out used by an outgoing dissolve
    xfade: float = 0.0  # dissolve length with the previous segment


def _segments(track: otio.schema.Track) -> list[_Segment]:
    segs: list[_Segment] = []
    pending: otio.schema.Transition | None = None
    for child in track:
        if isinstance(child, otio.schema.Transition):
            pending = child if _is_dissolve(child) else None
            continue
        if not isinstance(child, (otio.schema.Clip, otio.schema.Gap)):
            continue
        dur = child.duration().to_seconds()
        if dur <= 0:
            continue
        seg = _Segment(child, dur)
        if pending is not None and segs:
            before = min(pending.in_offset.to_seconds(), segs[-1].dur)
            after = min(pending.out_offset.to_seconds(), dur)
            if before + after > 0:
                segs[-1].tail = after
                seg.head = before
                seg.xfade = before + after
        pending = None
        segs.append(seg)
    return segs


def _add_segment(
    seg: _Segment,
    graph: FilterGraph,
    filter_parts: list[str],
    fps: float,
    width: int,
    height: int,
    project_dir: Path | None,
    alpha: bool,
    tag: str,
) -> tuple[str, str]:
    """Add one clip or gap; return its (video, audio) labels."""
    length = seg.head + seg.dur + seg.tail
    pix = "yuva444p" if alpha else "yuv420p"
    vlab, alab = f"{tag}v", f"{tag}a"
    url = None

    def add_input(kind: str, value: str) -> int:
        graph.inputs.append(InputSpec(kind, value))
        return len(graph.inputs) - 1

    if isinstance(seg.item, otio.schema.Clip):
        ref = seg.item.media_reference
        if ref is None or not hasattr(ref, "target_url"):
            raise ValueError(f"clip {seg.item.name!r} has no external target_url")
        url = ref.target_url
        if project_dir and not Path(url).is_absolute():
            url = str(project_dir / url)
        rng = seg.item.source_range
        start = (rng.start_time.to_seconds() if rng else 0.0) - seg.head
        lead = max(0.0, -start)  # head handle the source does not have
        start = max(0.0, start)
        idx = add_input("file", url)
        pad_color = ":color=black@0" if alpha else ""
        fx = evaluate_effects(seg.item, seg.dur / 2)
        grade = ""
        if (fx["brightness"], fx["contrast"], fx["saturation"]) != (0.0, 1.0, 1.0):
            grade = (f"eq=brightness={fx['brightness']}:contrast={fx['contrast']}"
                     f":saturation={fx['saturation']},")
        moved = (fx["opacity"], fx["x"], fx["y"], fx["scale"], fx["rotate"]) != (
            1.0, 0.0, 0.0, 1.0, 0.0)
        out_label = f"{tag}pre" if moved else vlab
        filter_parts.append(
            f"[{idx}:v]trim=start={start}:duration={length - lead},"
            f"setpts=PTS-STARTPTS,{grade}format={pix},"
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2{pad_color},"
            f"setsar=1,fps={fps},"
            f"tpad=start_mode=clone:start_duration={lead}"
            f":stop_mode=clone:stop_duration={length},"
            f"trim=duration={length},setpts=PTS-STARTPTS,settb=AVTB[{out_label}]"
        )
        if moved:
            angle = f"{fx['rotate']}*PI/180"
            canvas = "black@0.0" if alpha else "black"
            canvas_pix = "rgba" if alpha else "rgb24"
            filter_parts.append(
                f"[{out_label}]format=rgba,"
                f"colorchannelmixer=aa={fx['opacity']},"
                f"scale=w='max(1,iw*{fx['scale']})':h='max(1,ih*{fx['scale']})',"
                f"rotate=a='{angle}':ow='rotw({angle})':oh='roth({angle})'"
                f":c=black@0[{tag}fg]"
            )
            filter_parts.append(
                f"color=c={canvas}:s={width}x{height}:r={fps}:d={length},"
                f"format={canvas_pix}[{tag}bg]"
            )
            filter_parts.append(
                f"[{tag}bg][{tag}fg]overlay=x='(W-w)/2+({fx['x']})'"
                f":y='(H-h)/2+({fx['y']})':format=auto:shortest=1,"
                f"format={pix},setsar=1,fps={fps},settb=AVTB[{vlab}]"
            )
    else:
        idx = add_input("lavfi", f"color=c=black:s={width}x{height}:d={length}:r={fps}")
        clear = "format=rgba,colorchannelmixer=aa=0," if alpha else ""
        filter_parts.append(
            f"[{idx}:v]{clear}format={pix},setsar=1,settb=AVTB[{vlab}]"
        )

    if url is not None and _probe_audio(url):
        delay = int(round(lead * 1000))
        filter_parts.append(
            f"[{idx}:a]atrim=start={start}:duration={length - lead},"
            f"asetpts=PTS-STARTPTS,aresample=48000,"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"adelay={delay}:all=1,apad,atrim=duration={length}[{alab}]"
        )
    else:
        aidx = add_input("lavfi", f"anullsrc=r=48000:cl=stereo:d={length}")
        filter_parts.append(
            f"[{aidx}:a]aformat=sample_fmts=fltp:channel_layouts=stereo[{alab}]"
        )
    return f"[{vlab}]", f"[{alab}]"


def _flatten_track(
    segs: list[_Segment],
    graph: FilterGraph,
    filter_parts: list[str],
    fps: float,
    width: int,
    height: int,
    project_dir: Path | None,
    alpha: bool,
    prefix: str,
) -> tuple[str, str]:
    """Join a track's segments pairwise (concat or xfade)."""
    video = audio = ""
    total = 0.0
    for n, seg in enumerate(segs):
        v, a = _add_segment(seg, graph, filter_parts, fps, width, height,
                            project_dir, alpha, f"{prefix}{n}")
        length = seg.head + seg.dur + seg.tail
        if n == 0:
            video, audio, total = v, a, length
            continue
        vout, aout = f"[{prefix}j{n}v]", f"[{prefix}j{n}a]"
        if seg.xfade:
            filter_parts.append(
                f"{video}{v}xfade=transition=fade:duration={seg.xfade}"
                f":offset={total - seg.xfade},fps={fps},settb=AVTB{vout}"
            )
            filter_parts.append(f"{audio}{a}acrossfade=d={seg.xfade}{aout}")
        else:
            filter_parts.append(
                f"{video}{v}concat=n=2:v=1:a=0,fps={fps},settb=AVTB{vout}"
            )
            filter_parts.append(f"{audio}{a}concat=n=2:v=0:a=1{aout}")
        video, audio = vout, aout
        total += length - seg.xfade
    return video, audio


def flatten_timeline(
    tl: otio.schema.Timeline,
    fps: float,
    width: int,
    height: int,
    start_frame: int = 0,
    end_frame: int | None = None,
    project_dir: Path | None = None,
) -> FilterGraph:
    """
    Build a filter_complex for the whole timeline.

    The graph always covers the full timeline; the renderer cuts the
    requested frame range. Video tracks are overlaid bottom to top.
    """
    graph = FilterGraph()
    filter_parts: list[str] = []

    video_tracks = [
        t for t in tl.tracks if t.kind == otio.schema.TrackKind.Video
    ] or list(tl.tracks)
    tracks = [s for s in (_segments(t) for t in video_tracks) if s]
    if not tracks:
        raise ValueError("Timeline has no renderable content")

    # Pad shorter tracks so overlay neither freezes nor truncates.
    longest = max(sum(s.dur for s in segs) for segs in tracks)
    for segs in tracks:
        short = longest - sum(s.dur for s in segs)
        if short > 1e-6:
            gap = otio.schema.Gap(
                duration=otio.opentime.RationalTime(short * fps, fps))
            segs.append(_Segment(gap, short))

    videos: list[str] = []
    audios: list[str] = []
    for i, segs in enumerate(tracks):
        v, a = _flatten_track(segs, graph, filter_parts, fps, width, height,
                              project_dir, i > 0, f"t{i}_")
        videos.append(v)
        audios.append(a)

    current = videos[0]
    for i, upper in enumerate(videos[1:], 1):
        filter_parts.append(f"{current}{upper}overlay=0:0:format=auto[comp{i}]")
        current = f"[comp{i}]"
    filter_parts.append(f"{current}format=yuv420p[vout]")

    if len(audios) == 1:
        filter_parts.append(f"{audios[0]}anull[aout]")
    else:
        filter_parts.append(
            "".join(audios)
            + f"amix=inputs={len(audios)}:duration=longest:normalize=0[aout]"
        )

    graph.filter_complex = ";".join(filter_parts)
    return graph
