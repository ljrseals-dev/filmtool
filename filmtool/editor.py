"""Non-destructive OTIO timeline editing primitives.

The project timeline remains the editorial source of truth. Operations identify
clips by persistent IDs rather than display names and save through Project.save.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import math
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


def _persist_track_filmtool_metadata(project: Project, track: otio.schema.Track, metadata: dict[str, Any]) -> None:
    """Persist the filmtool metadata entry and restore it in-place on failure."""
    had_previous = "filmtool" in track.metadata
    previous = deepcopy(track.metadata.get("filmtool")) if had_previous else None
    try:
        track.metadata["filmtool"] = metadata
        project.save()
    except Exception:
        if had_previous:
            track.metadata["filmtool"] = previous
        elif "filmtool" in track.metadata:
            del track.metadata["filmtool"]
        raise


def _assert_unlocked(track: otio.schema.Track) -> None:
    """Fail closed when track lock metadata is malformed or the track is locked."""
    settings = track.metadata.get("filmtool")
    if settings is None:
        return
    if not hasattr(settings, "get"):
        raise ValueError(f"track {track.name!r} has invalid filmtool metadata")
    locked = settings.get("locked", False)
    if type(locked) is not bool:
        raise ValueError(f"track {track.name!r} has a non-boolean locked flag")
    if locked:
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
    if any(isinstance(item, otio.schema.Transition) for item in source_track):
        raise ValueError("source track contains transitions; refusing to orphan transition relationships")
    if any(isinstance(item, otio.schema.Transition) for item in target):
        raise ValueError("destination track contains transitions; refusing to rewire transition relationships")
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
    _persist_track_filmtool_metadata(project, track, metadata)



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
    _persist_track_filmtool_metadata(project, track, metadata)


def place_clip(
    project: Project,
    clip: otio.schema.Clip,
    track_index: int,
    start_frame: int,
) -> str:
    """Place a clip at an absolute project-frame position on one track.

    A gap may be split to make room. Existing clips are never overwritten or
    shifted: a collision is rejected. To create an overlap, place the clip on
    another video/audio track. The supplied clip is copied before insertion.
    """
    if project.timeline is None:
        raise ValueError("project has no timeline")
    if type(track_index) is not int or not 0 <= track_index < len(project.timeline.tracks):
        raise IndexError("destination track does not exist")
    if type(start_frame) is not int or start_frame < 0:
        raise ValueError("start_frame must be a non-negative integer")
    if not isinstance(clip, otio.schema.Clip):
        raise TypeError("clip must be an OpenTimelineIO Clip")
    if clip.source_range is None:
        raise ValueError("clip must have a source range")
    rate = float(project.fps)
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("project frame rate must be finite and positive")
    duration = clip.source_range.duration.rescaled_to(
        otio.opentime.RationalTime(1, rate)
    ).value
    duration_frames = round(duration)
    if duration_frames <= 0 or abs(duration - duration_frames) > 1e-6:
        raise ValueError("clip duration must be a positive whole number of project frames")

    track = project.timeline.tracks[track_index]
    _assert_unlocked(track)
    if any(isinstance(item, otio.schema.Transition) for item in track):
        raise ValueError(
            "destination track contains transitions; use another track to preserve transition relationships"
        )
    new_clip = deepcopy(clip)
    metadata = _filmtool_metadata(new_clip)
    existing_ids = {
        _filmtool_metadata(item).get("clip_id")
        for existing_track in project.timeline.tracks
        for item in existing_track
        if isinstance(item, otio.schema.Clip)
    }
    clip_id = metadata.get("clip_id")
    if not isinstance(clip_id, str) or not clip_id:
        clip_id = str(uuid.uuid4())
    elif clip_id in existing_ids:
        raise ValueError(f"duplicate clip identity: {clip_id}")
    metadata["clip_id"] = clip_id
    new_clip.metadata["filmtool"] = metadata

    cursor = 0
    insert_at = len(track)
    split_gap = None
    for index, item in enumerate(track):
        item_duration = item.duration().rescaled_to(
            otio.opentime.RationalTime(1, rate)
        ).value
        rounded_duration = round(item_duration)
        if abs(item_duration - rounded_duration) > 1e-6:
            raise ValueError("destination track contains an item not aligned to project frames")
        next_cursor = cursor + int(rounded_duration)
        if start_frame == cursor:
            if isinstance(item, otio.schema.Gap):
                if duration_frames > rounded_duration:
                    raise ValueError("placement exceeds the available gap; use another track for overlap")
                split_gap = (index, 0, int(rounded_duration) - duration_frames)
            else:
                raise ValueError(
                    "placement overlaps an existing item; use another track or an available gap"
                )
            break
        if cursor < start_frame < next_cursor:
            if not isinstance(item, otio.schema.Gap):
                raise ValueError("placement overlaps an existing item; use another track for overlap")
            if start_frame + duration_frames > next_cursor:
                raise ValueError("placement exceeds the available gap; use another track for overlap")
            split_gap = (index, start_frame - cursor, next_cursor - start_frame - duration_frames)
            break
        if start_frame < cursor:
            raise ValueError("placement position is not available")
        cursor = next_cursor
    else:
        if start_frame < cursor:
            raise ValueError("placement position is not available")
        insert_at = len(track)

    snapshot = deepcopy(project.timeline)
    try:
        if split_gap is not None:
            index, left_frames, right_frames = split_gap
            del track[index]
            offset = 0
            if left_frames:
                track.insert(index + offset, otio.schema.Gap(
                    duration=otio.opentime.RationalTime(left_frames, rate)))
                offset += 1
            track.insert(index + offset, new_clip)
            offset += 1
            if right_frames:
                track.insert(index + offset, otio.schema.Gap(
                    duration=otio.opentime.RationalTime(right_frames, rate)))
        else:
            if start_frame > cursor:
                track.insert(insert_at, otio.schema.Gap(
                    duration=otio.opentime.RationalTime(start_frame - cursor, rate)))
                insert_at += 1
            track.insert(insert_at, new_clip)
        project.save()
    except Exception:
        project.timeline = snapshot
        raise
    return clip_id



def move_clip_to_frame(
    project: Project,
    clip_id: str,
    destination_track: int,
    start_frame: int,
) -> None:
    """Move a clip to an absolute frame while preserving all other clip positions.

    The source location becomes a gap of equal duration (non-ripple move).
    Placement collisions are rejected; use a different track for overlaps.
    Tracks containing transitions are rejected so transition relationships are
    never silently reassigned.
    """
    if project.timeline is None:
        raise ValueError("project has no timeline")
    if type(destination_track) is not int or not 0 <= destination_track < len(project.timeline.tracks):
        raise IndexError("destination track does not exist")
    if type(start_frame) is not int or start_frame < 0:
        raise ValueError("start_frame must be a non-negative integer")
    source_track, source_index, clip = _locate(project, clip_id)
    target = project.timeline.tracks[destination_track]
    _assert_unlocked(source_track)
    _assert_unlocked(target)
    if source_track.kind != target.kind:
        raise ValueError("clips cannot move between video and audio tracks")
    if any(isinstance(item, otio.schema.Transition) for item in source_track):
        raise ValueError("source track contains transitions; refusing to orphan transition relationships")
    if any(isinstance(item, otio.schema.Transition) for item in target):
        raise ValueError("destination track contains transitions; refusing to rewire transition relationships")

    rate = float(project.fps)
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("project frame rate must be finite and positive")
    duration = clip.duration().rescaled_to(
        otio.opentime.RationalTime(1, rate)
    ).value
    duration_frames = round(duration)
    if duration_frames <= 0 or abs(duration - duration_frames) > 1e-6:
        raise ValueError("clip duration must be a positive whole number of project frames")

    snapshot = deepcopy(project.timeline)
    moved = deepcopy(clip)
    try:
        del source_track[source_index]
        source_track.insert(source_index, otio.schema.Gap(
            duration=otio.opentime.RationalTime(duration_frames, rate)
        ))
        place_clip(project, moved, destination_track, start_frame)
    except Exception:
        project.timeline = snapshot
        raise



def ripple_delete_clip(project: Project, clip_id: str) -> int:
    """Remove one clip and close its timeline space on the same track.

    The source media is never changed. Tracks containing transitions are
    rejected because deleting either transition neighbor requires explicit
    transition reconstruction. Returns the deleted clip duration in project
    frames.
    """
    if project.timeline is None:
        raise ValueError("project has no timeline")
    track, index, clip = _locate(project, clip_id)
    _assert_unlocked(track)
    if any(isinstance(item, otio.schema.Transition) for item in track):
        raise ValueError("track contains transitions; refusing to orphan transition relationships")
    rate = float(project.fps)
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("project frame rate must be finite and positive")
    duration = clip.duration().rescaled_to(
        otio.opentime.RationalTime(1, rate)
    ).value
    frames = round(duration)
    if frames <= 0 or abs(duration - frames) > 1e-6:
        raise ValueError("clip duration must be a positive whole number of project frames")

    snapshot = deepcopy(project.timeline)
    try:
        del track[index]
        project.save()
    except Exception:
        project.timeline = snapshot
        raise
    return int(frames)


def set_track_visibility(project: Project, track_index: int, visible: bool) -> None:
    """Persist video-track visibility without changing its audio routing."""
    if project.timeline is None or type(track_index) is not int or not 0 <= track_index < len(project.timeline.tracks):
        raise IndexError("track does not exist")
    if type(visible) is not bool:
        raise ValueError("visible must be a boolean")
    track = project.timeline.tracks[track_index]
    if track.kind != otio.schema.TrackKind.Video:
        raise ValueError("visibility applies only to video tracks")
    metadata = _filmtool_metadata(track)
    metadata["visible"] = visible
    _persist_track_filmtool_metadata(project, track, metadata)
