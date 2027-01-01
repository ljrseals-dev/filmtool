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
  - Bezier keyframe curves are approximated by deterministic per-frame expressions.
  - Audio from video-track clips and dedicated audio tracks is mixed, then
    the master chain runs last.
"""
from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import opentimelineio as otio

from .effects import DEFAULTS, effect_expression, evaluate_effects, is_animated_effect
from .paths import media_path
from .mixing import chain_suffix, master_filters, ALLOWED, _SAFE
from .audio import AudioChain, FilterNode
from .mixer import get_mixer
from .color_grading import grade_filter, timeline_grade, timeline_lut
from .analog_video import analog_video_filter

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


def _number_for_filter(value: float) -> str:
    """Format a validated numeric effect value for an FFmpeg expression."""
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError("effect value must be finite")
    return format(numeric, ".12g")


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
    gpu_scale: bool = False,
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
        url = str(media_path(url, project_dir))
        rng = seg.item.source_range
        start = (rng.start_time.to_seconds() if rng else 0.0) - seg.head
        lead = max(0.0, -start)  # head handle the source does not have
        start = max(0.0, start)
        idx = add_input("file", url)
        pad_color = ":color=black@0" if alpha else ""
        # Read static values at clip-local zero; keyframed parameters are
        # evaluated by FFmpeg on every frame, including transition handles.
        fx = evaluate_effects(seg.item, 0.0)
        expressions = {
            name: effect_expression(seg.item, name, "t", seg.head)
            for name in DEFAULTS
        }
        grade_animated = any(
            is_animated_effect(seg.item, name)
            for name in ("brightness", "contrast", "saturation")
        )
        grade = ""
        if grade_animated or (fx["brightness"], fx["contrast"], fx["saturation"]) != (0.0, 1.0, 1.0):
            grade = (
                f"eq=brightness='clip({expressions['brightness']},-1,1)'"
                f":contrast='clip({expressions['contrast']},0,3)'"
                f":saturation='clip({expressions['saturation']},0,3)'"
                f":eval=frame,"
            )
        # Analog-video treatment is clip-local and precedes track compositing.
        analog_signal = analog_video_filter(seg.item, stage="signal")
        analog_tape = analog_video_filter(seg.item, stage="tape")
        analog_display = analog_video_filter(seg.item, stage="display")
        analog_display_suffix = f"{analog_display}," if analog_display else ","
        grade += (analog_signal + ",") if analog_signal else ""
        grade += (analog_tape + ",") if analog_tape else ""
        transform_animated = any(
            is_animated_effect(seg.item, name)
            for name in ("opacity", "x", "y", "scale", "rotate")
        )
        moved = transform_animated or (
            fx["opacity"], fx["x"], fx["y"], fx["scale"], fx["rotate"]
        ) != (1.0, 0.0, 0.0, 1.0, 0.0)
        out_label = f"{tag}pre" if moved else vlab
        fit = "force_original_aspect_ratio=decrease"
        if gpu_scale and not alpha:  # transparent upper tracks stay on the CPU
            scale = (f"hwupload,scale_cuda=w={width}:h={height}:{fit}"
                     f":force_divisible_by=2,hwdownload,format=yuv420p")
        else:
            scale = f"scale={width}:{height}:{fit}"
        filter_parts.append(
            f"[{idx}:v]trim=start={start}:duration={length - lead},"
            f"setpts=PTS-STARTPTS,{grade}format={pix},"
            f"{scale},"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2{pad_color},"
            f"setsar=1,fps={fps},{analog_display_suffix}"
            f"tpad=start_mode=clone:start_duration={lead}"
            f":stop_mode=clone:stop_duration={length},"
            f"trim=duration={length},setpts=PTS-STARTPTS,settb=AVTB[{out_label}]"
        )
        if moved:
            opacity_animated = is_animated_effect(seg.item, "opacity")
            scale_animated = is_animated_effect(seg.item, "scale")
            rotate_animated = is_animated_effect(seg.item, "rotate")
            if opacity_animated:
                opacity_filter = (
                    "format=rgba,"
                    f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
                    f"a='alpha(X,Y)*clip({effect_expression(seg.item, 'opacity', 'T', seg.head)},0,1)',"
                )
            else:
                opacity_filter = f"format=rgba,colorchannelmixer=aa={fx['opacity']},"
            scale_value = (
                f"max(0.001,clip({expressions['scale']},0.001,1000))"
                if scale_animated else _number_for_filter(fx["scale"])
            )
            scale_filter = (
                f"scale=w='max(1,iw*({scale_value}))':"
                f"h='max(1,ih*({scale_value}))'"
                f"{':eval=frame' if scale_animated else ''},"
            )
            angle = (
                f"({expressions['rotate']})*PI/180"
                if rotate_animated else f"{fx['rotate']}*PI/180"
            )
            if scale_animated or rotate_animated:
                rotate_filter = (
                    f"rotate=a='{angle}':ow={width}:oh={height}:c=black@0"
                )
            else:
                rotate_filter = (
                    f"rotate=a='{angle}':ow='rotw({angle})':oh='roth({angle})':c=black@0"
                )
            canvas = "black@0.0" if alpha else "black"
            canvas_pix = "rgba" if alpha else "rgb24"
            filter_parts.append(
                f"[{out_label}]{opacity_filter}{scale_filter}"
                f"{rotate_filter}[{tag}fg]"
            )
            filter_parts.append(
                f"color=c={canvas}:s={width}x{height}:r={fps}:d={length},"
                f"format={canvas_pix}[{tag}bg]"
            )
            filter_parts.append(
                f"[{tag}bg][{tag}fg]overlay=x='(W-w)/2+({expressions['x']})'"
                f":y='(H-h)/2+({expressions['y']})':format=auto:shortest=1,"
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
            f"adelay={delay}:all=1,apad,atrim=duration={length}"
            f"{chain_suffix(seg.item)}[{alab}]"
        )
    else:
        aidx = add_input("lavfi", f"anullsrc=r=48000:cl=stereo:d={length}")
        filter_parts.append(
            f"[{aidx}:a]aformat=sample_fmts=fltp:channel_layouts=stereo"
            f"{chain_suffix(seg.item)}[{alab}]"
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
    gpu_scale: bool = False,
) -> tuple[str, str]:
    """Join a track's segments pairwise (concat or xfade)."""
    video = audio = ""
    total = 0.0
    for n, seg in enumerate(segs):
        v, a = _add_segment(seg, graph, filter_parts, fps, width, height,
                            project_dir, alpha, f"{prefix}{n}", gpu_scale)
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


def _flatten_audio_track(
    segs: list[_Segment],
    graph: FilterGraph,
    filter_parts: list[str],
    project_dir: Path | None,
    prefix: str,
) -> str:
    """Join one dedicated audio track (concat or acrossfade)."""
    audio = ""
    for n, seg in enumerate(segs):
        length = seg.head + seg.dur + seg.tail
        label = f"[{prefix}{n}a]"
        url = start = None
        lead = 0.0
        if isinstance(seg.item, otio.schema.Clip):
            url = getattr(seg.item.media_reference, "target_url", None)
            if url is None:
                raise ValueError(f"clip {seg.item.name!r} has no external target_url")
            url = str(media_path(url, project_dir))
            rng = seg.item.source_range
            start = (rng.start_time.to_seconds() if rng else 0.0) - seg.head
            lead, start = max(0.0, -start), max(0.0, start)
        idx = len(graph.inputs)
        if url is not None and _probe_audio(url):
            graph.inputs.append(InputSpec("file", url))
            filter_parts.append(
                f"[{idx}:a]atrim=start={start}:duration={length - lead},"
                f"asetpts=PTS-STARTPTS,aresample=48000,"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"adelay={int(round(lead * 1000))}:all=1,apad,"
                f"atrim=duration={length}{chain_suffix(seg.item)}{label}"
            )
        else:
            graph.inputs.append(InputSpec(
                "lavfi", f"anullsrc=r=48000:cl=stereo:d={length}"))
            filter_parts.append(
                f"[{idx}:a]aformat=sample_fmts=fltp:channel_layouts=stereo"
                f"{chain_suffix(seg.item)}{label}")
        if n == 0:
            audio = label
            continue
        out = f"[{prefix}j{n}a]"
        join = f"acrossfade=d={seg.xfade}" if seg.xfade else "concat=n=2:v=0:a=1"
        filter_parts.append(f"{audio}{label}{join}{out}")
        audio = out
    return audio


def _track_audio_flags(track: otio.schema.Track) -> tuple[bool, bool]:
    """Read validated mute/solo metadata; malformed state fails closed."""
    metadata = track.metadata.get("filmtool") or {}
    if not hasattr(metadata, "get"):
        raise ValueError("track filmtool metadata must be a mapping")
    muted = metadata.get("muted", False)
    solo = metadata.get("solo", False)
    if type(muted) is not bool or type(solo) is not bool:
        raise ValueError("track muted/solo metadata must be booleans")
    return muted, solo



def _apply_mixer_state(tl, track_audio, filter_parts: list[str], fps: float = 30.0) -> list[str]:
    """Apply optional project mixer routing to audio labels in deterministic FFmpeg rendering."""
    state = get_mixer(tl)
    if state is None:
        return [label for _, label in track_audio if label]
    state.validate()
    by_source = {}
    for channel in state.channels.values():
        for key in (channel.source_track or channel.id, channel.name):
            by_source.setdefault(key, set()).add(channel.id)
    incoming = {key: [] for key in state.channels}
    unbound = []
    bound = False
    for track, label in track_audio:
        if not label:
            continue
        metadata = track.metadata.get("filmtool") or {}
        explicit = metadata.get("mixer_channel_id") if hasattr(metadata, "get") else None
        candidates = {explicit} if explicit is not None else by_source.get(track.name, set())
        if explicit is not None and (not isinstance(explicit, str) or explicit not in state.channels):
            raise ValueError("track mixer_channel_id references an unknown mixer channel")
        if len(candidates) > 1:
            raise ValueError(f"ambiguous mixer channel binding for track {track.name!r}")
        if candidates:
            incoming[next(iter(candidates))].append(label)
            bound = True
        else:
            unbound.append(label)
    if not bound:
        return [label for _, label in track_audio if label]

    serial = 0
    def apply(label, filters, tag):
        nonlocal serial
        if not filters:
            return label
        out = f"[{tag}_{serial}]"
        serial += 1
        filter_parts.append(f"{label}{filters}{out}")
        return out

    def combine(labels, tag):
        nonlocal serial
        labels = [x for x in labels if x]
        if not labels:
            return ""
        if len(labels) == 1:
            return labels[0]
        out = f"[{tag}_{serial}]"
        serial += 1
        filter_parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:normalize=0{out}")
        return out

    def inserts_for(channel):
        nodes = []
        for item in channel.inserts:
            if not hasattr(item, "get"):
                raise ValueError("mixer insert must be a mapping")
            name, params = item.get("name"), item.get("params") or {}
            if name not in ALLOWED or not hasattr(params, "items"):
                raise ValueError(f"unsupported or malformed mixer insert: {name!r}")
            clean = {str(k): str(v) for k, v in params.items()}
            for key, value in clean.items():
                if not (_SAFE.fullmatch(key) and _SAFE.fullmatch(value)):
                    raise ValueError(f"unsafe mixer insert parameter: {key!r}={value!r}")
            nodes.append(FilterNode(name, clean))
        return AudioChain(nodes).compile_ffmpeg_af()

    # Topological source-first order; validate() has already rejected cycles.
    order, visited = [], set()
    def visit(node):
        if node in visited:
            return
        visited.add(node)
        channel = state.get_channel(node)
        targets = ([channel.output_id] if channel.output_id else [])
        targets.extend(s.target_id for s in channel.sends if s.enabled)
        for target in targets:
            visit(target)
        order.append(node)
    for channel_id in state.channels:
        visit(channel_id)
    order.reverse()

    incoming[state.master_id].extend(unbound)
    master_inputs = []
    for channel_id in order:
        channel = state.get_channel(channel_id)
        source = combine(incoming[channel_id], "mixer_bus")
        if not source:
            continue
        insert_chain = inserts_for(channel)
        if insert_chain:
            source = apply(source, insert_chain + ",", "mixer_insert")

        # Pre-fader sends tap after inserts, before the channel fader.
        for index, send in enumerate(channel.sends):
            if send.enabled and send.pre_fader:
                tap = apply(source, f"volume={send.level_db:.12g}dB,", "mixer_send_pre")
                incoming[send.target_id].append(tap)

        audible = state.audible(channel_id)
        gain_lane = channel.automation.get("gain_db")
        if audible and gain_lane is not None and gain_lane.mode.value == "read" and gain_lane.points:
            from .mixer import ffmpeg_automation_expression
            gain_expression = ffmpeg_automation_expression(gain_lane, channel.gain_db, fps)
            fader = f"volume=exp(({gain_expression})*0.11512925464970229):eval=frame"
        else:
            fader = f"volume={channel.gain_db:.12g}dB" if audible else "volume=0"
        # Stereo balance keeps the centered signal at unity; the standalone
        # constant_power_pan helper remains available for mono-source panning.
        left = 1.0 if channel.pan >= 0 else 1.0 + channel.pan
        right = 1.0 - channel.pan if channel.pan >= 0 else 1.0
        if channel.channel_count in (1, 2):
            fader += f",pan=stereo|c0={left:.12g}*c0|c1={right:.12g}*c1"
        main = apply(source, fader, "mixer_fader")

        # Post-fader sends tap after gain and pan.
        for index, send in enumerate(channel.sends):
            if send.enabled and not send.pre_fader:
                tap = apply(main, f"volume={send.level_db:.12g}dB,", "mixer_send_post")
                incoming[send.target_id].append(tap)

        if channel.kind == "master":
            master_inputs.append(main)
        else:
            incoming[channel.output_id or state.master_id].append(main)

    result = combine(master_inputs, "master_output")
    return [result] if result else []


def flatten_timeline(
    tl: otio.schema.Timeline,
    fps: float,
    width: int,
    height: int,
    start_frame: int = 0,
    end_frame: int | None = None,
    project_dir: Path | None = None,
    gpu_scale: bool = False,
) -> FilterGraph:
    """
    Build a filter_complex for the whole timeline.

    The graph always covers the full timeline; the renderer cuts the
    requested frame range. Video tracks are overlaid bottom to top.
    """
    graph = FilterGraph()
    filter_parts: list[str] = []

    def track_video_visible(track: otio.schema.Track) -> bool:
        metadata = track.metadata.get("filmtool") or {}
        if not hasattr(metadata, "get"):
            raise ValueError("track filmtool metadata must be a mapping")
        visible = metadata.get("visible", True)
        if type(visible) is not bool:
            raise ValueError("track visible metadata must be a boolean")
        return visible

    video_tracks = [
        t for t in tl.tracks
        if t.kind != otio.schema.TrackKind.Audio and track_video_visible(t)
    ]
    video = [(t, s) for t in video_tracks if (s := _segments(t))]
    sound = [
        (t, s) for t in tl.tracks
        if t.kind == otio.schema.TrackKind.Audio and (s := _segments(t))
    ]
    if not video and not sound:
        raise ValueError("Timeline has no renderable content")

    # Pad shorter tracks so overlay neither freezes nor truncates.
    longest = max(sum(s.dur for s in segs) for _, segs in video + sound)
    if not video:  # audio-only timeline: render over black
        video = [(otio.schema.Track(), [])]
    for _, segs in video + sound:
        short = longest - sum(s.dur for s in segs)
        if short > 1e-6:
            gap = otio.schema.Gap(
                duration=otio.opentime.RationalTime(short * fps, fps))
            segs.append(_Segment(gap, short))

    videos: list[str] = []
    audios: list[tuple[otio.schema.Track, str]] = []
    audio_sources = [track for track, _ in video + sound]
    solo_active = any(
        solo and not muted
        for muted, solo in (_track_audio_flags(track) for track in audio_sources)
    )

    def with_track_chain(label: str, track, name: str) -> str:
        if not label:
            return label
        suffix = chain_suffix(track)
        muted, solo = _track_audio_flags(track)
        silence = muted or (solo_active and not solo)
        filters = [suffix[1:]] if suffix else []
        if silence:
            filters.append("volume=0")
        if not filters:
            return label
        filter_parts.append(f"{label}{','.join(filters)}[{name}]")
        return f"[{name}]"

    for i, (track, segs) in enumerate(video):
        v, a = _flatten_track(segs, graph, filter_parts, fps, width, height,
                              project_dir, i > 0, f"t{i}_", gpu_scale)
        videos.append(v)
        if a:
            audios.append((track, with_track_chain(a, track, f"vchain{i}")))
    for i, (track, segs) in enumerate(sound):
        a = _flatten_audio_track(segs, graph, filter_parts, project_dir, f"s{i}_")
        audios.append((track, with_track_chain(a, track, f"achain{i}")))

    current = videos[0]
    for i, upper in enumerate(videos[1:], 1):
        filter_parts.append(f"{current}{upper}overlay=0:0:format=auto[comp{i}]")
        current = f"[comp{i}]"
    lut = timeline_lut(tl)
    if lut is not None:
        lut_path, lut_intensity = lut
        if lut_intensity > 0.0:
            filter_parts.append(f"{current}split=2[lut_base][lut_source]")
            filter_parts.append(f"[lut_source]lut3d=file='{lut_path}'[lut_processed]")
            filter_parts.append(
                f"[lut_base][lut_processed]blend=all_expr='A*(1-{lut_intensity:.12g})+B*{lut_intensity:.12g}'[lut_mix]"
            )
            current = "[lut_mix]"
    grade = timeline_grade(tl)
    grade_chain = grade_filter(grade) if grade is not None else ""
    if grade_chain:
        filter_parts.append(f"{current}{grade_chain},format=yuv420p[vout]")
    else:
        filter_parts.append(f"{current}format=yuv420p[vout]")

    mixer_audios = _apply_mixer_state(tl, audios, filter_parts, fps)
    if not mixer_audios:
        raise ValueError("mixer routing produced no master audio")
    if len(mixer_audios) > 1:
        audio_mix = f"{''.join(mixer_audios)}amix=inputs={len(mixer_audios)}:duration=longest:normalize=0,"
    else:
        audio_mix = mixer_audios[0]
    master_chain = master_filters(tl)
    # A single audio label must be consumed by a filter before it can be
    # relabelled. Without a master chain, use an explicit pass-through node;
    # otherwise FFmpeg parses adjacent labels as an empty filter.
    if not master_chain:
        master_chain = "anull"
    filter_parts.append(audio_mix + master_chain + "[aout]")

    graph.filter_complex = ";".join(filter_parts)
    return graph
