"""Apply nle_core edits to a Project track, saving atomically.

Single track only: linked audio/video is NOT kept in sync. Tracks with
transitions are refused, matching filmtool.editor.

    edit_track(project, 0, nle_core.roll, 0, 5)
"""
from __future__ import annotations

from copy import deepcopy
import uuid

import opentimelineio as otio

from . import nle_core as core
from .editor import _assert_unlocked, ensure_clip_ids


def _frames(time, rate: float) -> int:
    value = time.rescaled_to(rate).value
    if abs(value - round(value)) > 1e-6:
        raise core.EditError("item is not aligned to project frames")
    return round(value)


def item_from_clip(clip, rate: float) -> core.Item:
    source = clip.source_range
    if source is None:
        raise core.EditError("clip has no source range")
    if source.start_time.rate != rate or source.duration.rate != rate:
        raise core.EditError("clip rate differs from the project rate")
    ref = clip.media_reference
    bounds = ref.available_range if ref is not None else None
    avail = None
    if bounds is not None:
        first = _frames(bounds.start_time, rate)
        avail = (first, first + _frames(bounds.duration, rate))
    return core.Item(_frames(source.duration, rate),
                     _frames(source.start_time, rate), clip, avail)


def edit_track(project, track_index: int, operation, *args) -> None:
    if project.timeline is None:
        raise ValueError("project has no timeline")
    if type(track_index) is not int or not 0 <= track_index < len(project.timeline.tracks):
        raise IndexError("track does not exist")
    track = project.timeline.tracks[track_index]
    # Reject unsafe edits before ensure_clip_ids can persist legacy-ID metadata.
    _assert_unlocked(track)
    if any(not isinstance(child, (otio.schema.Clip, otio.schema.Gap)) for child in track):
        raise core.EditError("tracks with transitions or nested items are not supported")
    ensure_clip_ids(project)
    rate = float(project.fps)
    items = []
    for child in track:
        if isinstance(child, otio.schema.Clip):
            items.append(item_from_clip(child, rate))
        elif isinstance(child, otio.schema.Gap):
            items.append(core.Item(_frames(child.duration(), rate)))
        else:
            raise core.EditError("tracks with transitions or nested items are not supported")

    result = operation(items, *args)

    def time(value):
        return otio.opentime.RationalTime(value, rate)

    children, seen = [], set()
    for item in result:
        if item.gap:
            children.append(otio.schema.Gap(duration=time(item.dur)))
            continue
        clip = deepcopy(item.ref)
        clip.source_range = otio.opentime.TimeRange(time(item.start), time(item.dur))
        metadata = dict(clip.metadata.get("filmtool", {}))
        clip_id = metadata.get("clip_id")
        if not clip_id or clip_id in seen:  # new clip, or right half of a split
            clip_id = str(uuid.uuid4())
        seen.add(clip_id)
        metadata["clip_id"] = clip_id
        clip.metadata["filmtool"] = metadata
        children.append(clip)

    snapshot = deepcopy(project.timeline)
    try:
        del track[:]
        track.extend(children)
        ensure_clip_ids(project)  # rejects IDs duplicated across tracks
        project.save()
    except Exception:
        project.timeline = snapshot
        raise
