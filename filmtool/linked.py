"""Transactional linked audio/video clip associations and synchronized edits.

Links are explicit project metadata, not inferred from clip names or media paths.
The stored per-clip offset preserves intentional audio/video sync offsets.
"""
from __future__ import annotations

from copy import deepcopy
import uuid

import opentimelineio as otio

from .editor import _assert_unlocked, _filmtool_metadata, _locate, move_clip_to_frame, trim_clip
from .project import Project


def _frame_value(value, rate: float) -> int:
    frames = value.rescaled_to(otio.opentime.RationalTime(1, rate)).value
    rounded = round(frames)
    if abs(frames - rounded) > 1e-6:
        raise ValueError("linked A/V clips must be aligned to project frames")
    return int(rounded)


def _clip_start(track, index: int, rate: float) -> int:
    total = 0
    for item in list(track)[:index]:
        total += _frame_value(item.duration(), rate)
    return total


def _inventory(project: Project):
    if project.timeline is None:
        raise ValueError("project has no timeline")
    from .editor import ensure_clip_ids
    locations = ensure_clip_ids(project)
    return {entry.clip_id: entry for entry in locations}


def linked_clip_ids(project: Project, clip_id: str) -> tuple[str, ...]:
    """Return the persisted A/V group containing clip_id, or its singleton."""
    _inventory(project)
    _track, _index, clip = _locate(project, clip_id)
    link = _filmtool_metadata(clip).get("av_link")
    if link is None:
        return (clip_id,)
    if not hasattr(link, "get") or not isinstance(link.get("group_id"), str):
        raise ValueError("clip has malformed A/V link metadata")
    group = link["group_id"]
    members = []
    for track in project.timeline.tracks:
        for item in track:
            if isinstance(item, otio.schema.Clip):
                candidate = _filmtool_metadata(item).get("av_link")
                if hasattr(candidate, "get") and candidate.get("group_id") == group:
                    members.append(_filmtool_metadata(item).get("clip_id"))
    if len(members) != 2 or clip_id not in members:
        raise ValueError("A/V link group is incomplete or malformed")
    return tuple(members)


def link_av(project: Project, video_clip_id: str, audio_clip_id: str) -> str:
    """Link exactly one video and one audio clip, preserving their timeline offset."""
    if video_clip_id == audio_clip_id:
        raise ValueError("video and audio clip IDs must differ")
    video_track, video_index, video = _locate(project, video_clip_id)
    audio_track, audio_index, audio = _locate(project, audio_clip_id)
    if video_track.kind != otio.schema.TrackKind.Video:
        raise ValueError("video_clip_id must identify a video-track clip")
    if audio_track.kind != otio.schema.TrackKind.Audio:
        raise ValueError("audio_clip_id must identify an audio-track clip")
    _assert_unlocked(video_track)
    _assert_unlocked(audio_track)
    if any(isinstance(x, otio.schema.Transition) for track in (video_track, audio_track) for x in track):
        raise ValueError("tracks with transitions cannot be linked")
    rate = float(project.fps)
    vstart = _clip_start(video_track, video_index, rate)
    astart = _clip_start(audio_track, audio_index, rate)
    vdur = _frame_value(video.duration(), rate)
    adur = _frame_value(audio.duration(), rate)
    if vdur != adur:
        raise ValueError("linked A/V clips must have equal durations")
    for clip in (video, audio):
        if _filmtool_metadata(clip).get("av_link") is not None:
            raise ValueError("clip is already linked; unlink it before relinking")
    group_id = str(uuid.uuid4())
    snapshot = deepcopy(project.timeline)
    try:
        for clip, start in ((video, vstart), (audio, astart)):
            metadata = _filmtool_metadata(clip)
            metadata["av_link"] = {"group_id": group_id, "offset_frames": start - min(vstart, astart)}
            clip.metadata["filmtool"] = metadata
        project.save()
    except Exception:
        project.timeline = snapshot
        raise
    return group_id


def unlink_av(project: Project, clip_id: str) -> tuple[str, ...]:
    """Remove a complete two-clip association without changing either timeline."""
    ids = linked_clip_ids(project, clip_id)
    if len(ids) == 1:
        return ids
    snapshot = deepcopy(project.timeline)
    try:
        for member_id in ids:
            _track, _index, clip = _locate(project, member_id)
            metadata = _filmtool_metadata(clip)
            metadata.pop("av_link", None)
            clip.metadata["filmtool"] = metadata
        project.save()
    except Exception:
        project.timeline = snapshot
        raise
    return ids


def _move_clip_by_delta(project: Project, clip_id: str, delta_frames: int) -> None:
    """Move a clip by inserting/consuming timeline gap space on its own track."""
    track, index, clip = _locate(project, clip_id)
    _assert_unlocked(track)
    if any(isinstance(item, otio.schema.Transition) for item in track):
        raise ValueError("tracks with transitions cannot be moved as linked A/V")
    rate = float(project.fps)
    duration = _frame_value(clip.duration(), rate)
    if delta_frames > 0:
        moved = deepcopy(clip)
        del track[index]
        track.insert(index, otio.schema.Gap(
            duration=otio.opentime.RationalTime(delta_frames, rate)
        ))
        track.insert(index + 1, moved)
        return
    if delta_frames < 0:
        amount = -delta_frames
        if index == 0 or not isinstance(track[index - 1], otio.schema.Gap):
            raise ValueError("linked move earlier requires an available preceding gap")
        preceding = track[index - 1]
        available = _frame_value(preceding.duration(), rate)
        if amount > available:
            raise ValueError("linked move earlier exceeds the available preceding gap")
        moved = deepcopy(clip)
        remaining = available - amount
        del track[index]
        if remaining:
            preceding.duration = otio.opentime.RationalTime(remaining, rate)
            track.insert(index, moved)
        else:
            del track[index - 1]
            track.insert(index - 1, moved)


def move_linked_av(project: Project, clip_id: str, delta_frames: int) -> tuple[str, ...]:
    """Move both linked streams by the same delta, preserving their relative offset.

    Moving later inserts explicit timeline gap before each clip. Moving earlier
    consumes an immediately preceding gap and fails closed if either track lacks
    sufficient room. All linked members are changed and saved atomically.
    """
    if type(delta_frames) is not int:
        raise ValueError("delta_frames must be an integer")
    ids = linked_clip_ids(project, clip_id)
    if len(ids) == 1:
        raise ValueError("clip is not linked to an audio/video partner")
    if delta_frames == 0:
        return ids
    for member_id in ids:
        track, index, clip = _locate(project, member_id)
        _assert_unlocked(track)
        start = _clip_start(track, index, float(project.fps))
        if start + delta_frames < 0:
            raise ValueError("linked move would place a clip before frame zero")
        if any(isinstance(item, otio.schema.Transition) for item in track):
            raise ValueError("tracks with transitions cannot be moved as linked A/V")
        if delta_frames < 0:
            if index == 0 or not isinstance(track[index - 1], otio.schema.Gap):
                raise ValueError("linked move earlier requires an available preceding gap")
            if -delta_frames > _frame_value(track[index - 1].duration(), float(project.fps)):
                raise ValueError("linked move earlier exceeds the available preceding gap")
    snapshot = deepcopy(project.timeline)
    try:
        for member_id in ids:
            _move_clip_by_delta(project, member_id, delta_frames)
        project.save()
    except Exception:
        project.timeline = snapshot
        project.save()
        raise
    return ids


def trim_linked_av(project: Project, clip_id: str, start_frame: int, end_frame: int) -> tuple[str, ...]:
    """Apply identical source-relative trim bounds to both streams as one transaction."""
    if type(start_frame) is not int or type(end_frame) is not int or start_frame < 0 or end_frame <= start_frame:
        raise ValueError("trim bounds must be integers satisfying 0 <= start_frame < end_frame")
    ids = linked_clip_ids(project, clip_id)
    if len(ids) == 1:
        raise ValueError("clip is not linked to an audio/video partner")
    for member_id in ids:
        track, _index, clip = _locate(project, member_id)
        _assert_unlocked(track)
        if end_frame > _frame_value(clip.duration(), float(project.fps)):
            raise ValueError("linked trim exceeds a clip's current source range")
    snapshot = deepcopy(project.timeline)
    try:
        for member_id in ids:
            trim_clip(project, member_id, start_frame, end_frame)
    except Exception:
        project.timeline = snapshot
        project.save()
        raise
    return ids
