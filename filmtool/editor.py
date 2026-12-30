"""Non-destructive OTIO timeline editing primitives.

The project timeline remains the editorial source of truth. Operations identify
clips by persistent IDs rather than display names and save through Project.save.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import uuid
from typing import Any

import opentimelineio as otio

from .project import Project


@dataclass(frozen=True)
class ClipLocation:
    clip_id: str
    track_index: int
    item_index: int
    name: str
    duration_frames: int
    rate: float


def _filmtool_metadata(item: Any) -> dict[str, Any]:
    """Return a plain copy; OTIO nested metadata mutations require reassignment."""
    metadata = item.metadata.get("filmtool")
    if metadata is None:
        return {}
    if not hasattr(metadata, "items"):
        raise ValueError("filmtool metadata must be a mapping")
    return dict(metadata.items())


def _assert_unlocked(track: otio.schema.Track) -> None:
    settings = track.metadata.get("filmtool")
    if settings is not None and hasattr(settings, "get") and settings.get("locked") is True:
        raise PermissionError(f"track {track.name!r} is locked")


def ensure_clip_ids(project: Project) -> list[ClipLocation]:
    """Assign persistent IDs to legacy clips and return an inventory."""
    if project.timeline is None:
        raise ValueError("project has no timeline")
    seen: set[str] = set()
    result: list[ClipLocation] = []
    changed = False
    for track_index, track in enumerate(project.timeline.tracks):
        for item_index, item in enumerate(track):
            if not isinstance(item, otio.schema.Clip):
                continue
            metadata = _filmtool_metadata(item)
            clip_id = metadata.get("clip_id")
            if not isinstance(clip_id, str) or not clip_id:
                clip_id = str(uuid.uuid4())
                metadata["clip_id"] = clip_id
                changed = True
            item.metadata["filmtool"] = metadata
            if clip_id in seen:
                raise ValueError(f"duplicate clip identity: {clip_id}")
            seen.add(clip_id)
            source_range = item.source_range
            if source_range is None:
                raise ValueError(f"clip {item.name!r} has no source range")
            rate = source_range.start_time.rate
            frames = source_range.duration.rescaled_to(rate).value
            rounded = round(frames)
            if abs(frames - rounded) > 1e-6:
                raise ValueError(f"clip {item.name!r} duration is not frame-aligned")
            result.append(ClipLocation(
                clip_id=clip_id, track_index=track_index, item_index=item_index,
                name=item.name or "", duration_frames=int(rounded), rate=rate,
            ))
    if changed:
        project.save()
    return result


def _locate(project: Project, clip_id: str) -> tuple[otio.schema.Track, int, otio.schema.Clip]:
    if not isinstance(clip_id, str) or not clip_id:
        raise ValueError("clip_id is required")
    matches = [entry for entry in ensure_clip_ids(project) if entry.clip_id == clip_id]
    if len(matches) != 1:
        raise KeyError(f"unknown clip ID: {clip_id}")
    location = matches[0]
    track = project.timeline.tracks[location.track_index]
    item = track[location.item_index]
    if not isinstance(item, otio.schema.Clip):
        raise ValueError("clip inventory changed during edit")
    return track, location.item_index, item


def timeline_inventory(project: Project) -> list[ClipLocation]:
    """Return clip identities and frame durations in timeline order."""
    return ensure_clip_ids(project)


def add_track(project: Project, name: str, kind: str = "video") -> int:
    """Add an empty video or audio track and persist the project."""
    if project.timeline is None:
        raise ValueError("project has no timeline")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("track name must be non-empty")
    if any(track.name == name for track in project.timeline.tracks):
        raise ValueError(f"track name already exists: {name}")
    kinds = {"video": otio.schema.TrackKind.Video, "audio": otio.schema.TrackKind.Audio}
    if kind not in kinds:
        raise ValueError("track kind must be 'video' or 'audio'")
    project.timeline.tracks.append(otio.schema.Track(name=name, kind=kinds[kind]))
    project.save()
    return len(project.timeline.tracks) - 1


def split_clip(project: Project, clip_id: str, offset_frames: int) -> tuple[str, str]:
    """Split a clip at a frame offset from its current source in-point."""
    if type(offset_frames) is not int or offset_frames <= 0:
        raise ValueError("offset_frames must be a positive integer")
    track, index, clip = _locate(project, clip_id)
    _assert_unlocked(track)
    source = clip.source_range
    rate = source.start_time.rate
    duration_frames = source.duration.rescaled_to(rate).value
    if offset_frames >= duration_frames:
        raise ValueError("split point must be inside the clip")
    before, after = deepcopy(clip), deepcopy(clip)
    original_id = _filmtool_metadata(before)["clip_id"]
    right_id = str(uuid.uuid4())
    split_time = otio.opentime.RationalTime(source.start_time.value + offset_frames, rate)
    before.source_range = otio.opentime.TimeRange(
        source.start_time, otio.opentime.RationalTime(offset_frames, rate))
    after.source_range = otio.opentime.TimeRange(
        split_time, otio.opentime.RationalTime(duration_frames - offset_frames, rate))
    before_metadata = _filmtool_metadata(before)
    before_metadata["clip_id"] = original_id
    before.metadata["filmtool"] = before_metadata
    after_metadata = _filmtool_metadata(after)
    after_metadata["clip_id"] = right_id
    after.metadata["filmtool"] = after_metadata
    snapshot = deepcopy(project.timeline)
    try:
        del track[index]
        track.insert(index, before)
        track.insert(index + 1, after)
        project.save()
    except Exception:
        project.timeline = snapshot
        raise
    return original_id, right_id


def trim_clip(project: Project, clip_id: str, start_frame: int, end_frame: int) -> None:
    """Set a clip's source range using offsets relative to its current in-point."""
    if type(start_frame) is not int or type(end_frame) is not int:
        raise ValueError("trim bounds must be integer frame offsets")
    if start_frame < 0 or end_frame <= start_frame:
        raise ValueError("trim requires 0 <= start_frame < end_frame")
    track, _, clip = _locate(project, clip_id)
    _assert_unlocked(track)
    source = clip.source_range
    rate = source.start_time.rate
    available_frames = source.duration.rescaled_to(rate).value
    if end_frame > available_frames:
        raise ValueError("trim exceeds the clip's current source range")
    snapshot = deepcopy(project.timeline)
    try:
        clip.source_range = otio.opentime.TimeRange(
            otio.opentime.RationalTime(source.start_time.value + start_frame, rate),
            otio.opentime.RationalTime(end_frame - start_frame, rate))
        project.save()
    except Exception:
        project.timeline = snapshot
        raise


def move_clip(project: Project, clip_id: str, destination_track: int, destination_index: int) -> None:
    """Move a clip to an item index on a compatible track without changing source media."""
    if project.timeline is None:
        raise ValueError("project has no timeline")
    if type(destination_track) is not int or not 0 <= destination_track < len(project.timeline.tracks):
        raise IndexError("destination track does not exist")
    if type(destination_index) is not int or destination_index < 0:
        raise ValueError("destination_index must be a non-negative integer")
    source_track, source_index, clip = _locate(project, clip_id)
    target = project.timeline.tracks[destination_track]
    _assert_unlocked(source_track)
    _assert_unlocked(target)
    if source_track.kind != target.kind:
        raise ValueError("clips cannot move between video and audio tracks")
    max_index = len(target) - (1 if target is source_track else 0)
    if destination_index > max_index:
        raise IndexError("destination item index is outside the track")
    snapshot = deepcopy(project.timeline)
    try:
        del source_track[source_index]
        target.insert(destination_index, clip)
        project.save()
    except Exception:
        project.timeline = snapshot
        raise


def set_track_locked(project: Project, track_index: int, locked: bool) -> None:
    """Persist the editing lock state for a track."""
    if project.timeline is None or type(track_index) is not int or not 0 <= track_index < len(project.timeline.tracks):
        raise IndexError("track does not exist")
    if type(locked) is not bool:
        raise ValueError("locked must be a boolean")
    track = project.timeline.tracks[track_index]
    metadata = _filmtool_metadata(track)
    metadata["locked"] = locked
    track.metadata["filmtool"] = metadata
    project.save()



def set_track_audio_state(
    project: Project,
    track_index: int,
    *,
    muted: bool | None = None,
    solo: bool | None = None,
) -> None:
    """Persist track mute/solo state without changing source clips or audio."""
    if project.timeline is None or type(track_index) is not int or not 0 <= track_index < len(project.timeline.tracks):
        raise IndexError("track does not exist")
    if muted is None and solo is None:
        raise ValueError("at least one of muted or solo must be provided")
    if muted is not None and type(muted) is not bool:
        raise ValueError("muted must be a boolean")
    if solo is not None and type(solo) is not bool:
        raise ValueError("solo must be a boolean")
    track = project.timeline.tracks[track_index]
    metadata = _filmtool_metadata(track)
    if muted is not None:
        metadata["muted"] = muted
    if solo is not None:
        metadata["solo"] = solo
    previous = _filmtool_metadata(track)
    try:
        track.metadata["filmtool"] = metadata
        project.save()
    except Exception:
        track.metadata["filmtool"] = previous
        raise
