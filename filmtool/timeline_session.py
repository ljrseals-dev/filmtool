"""Session-scoped timeline editing, ripple operations, snapping and undo/redo.

Undo history is intentionally in-memory for one editing session. The canonical
project timeline remains OpenTimelineIO and every committed edit is saved via
Project.save(); reopening a project restores the edit, not the transient stack.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable

import opentimelineio as otio

from .editor import (
    _assert_unlocked,
    _filmtool_metadata,
    _locate,
    add_track,
    move_clip,
    move_clip_to_frame,
    place_clip,
    set_track_audio_state,
    set_track_locked,
    split_clip,
    trim_clip,
)
from .project import Project
from . import nle_core
from .nle_ops import edit_track
from .linked import link_av, unlink_av, move_linked_av, trim_linked_av


def set_track_visible(project: Project, track_index: int, visible: bool) -> None:
    """Persist video-track visibility without changing or deleting its contents."""
    if project.timeline is None or type(track_index) is not int or not 0 <= track_index < len(project.timeline.tracks):
        raise IndexError("track does not exist")
    if type(visible) is not bool:
        raise ValueError("visible must be a boolean")
    track = project.timeline.tracks[track_index]
    if track.kind != otio.schema.TrackKind.Video:
        raise ValueError("visibility is only defined for video tracks")
    metadata = _filmtool_metadata(track)
    metadata["visible"] = visible
    previous = _filmtool_metadata(track)
    try:
        track.metadata["filmtool"] = metadata
        project.save()
    except Exception:
        track.metadata["filmtool"] = previous
        raise


def ripple_trim_clip(
    project: Project, clip_id: str, start_frame: int, end_frame: int
) -> None:
    """Trim source in/out and ripple following items earlier by removed frames.

    Bounds are offsets into the clip's current source range. This operation only
    shortens; extending requires verified source handles and is deliberately not
    inferred. OTIO's sequential track model moves following items automatically
    when the clip duration shrinks.
    """
    if type(start_frame) is not int or type(end_frame) is not int:
        raise ValueError("trim bounds must be integer frame offsets")
    if start_frame < 0 or end_frame <= start_frame:
        raise ValueError("ripple trim requires 0 <= start_frame < end_frame")
    track, _, clip = _locate(project, clip_id)
    _assert_unlocked(track)
    if any(isinstance(item, otio.schema.Transition) for item in track):
        raise ValueError("track contains transitions; refusing to alter transition relationships")
    source = clip.source_range
    rate = source.start_time.rate
    available = source.duration.rescaled_to(rate).value
    if end_frame > available:
        raise ValueError("ripple trim exceeds the clip's current source range")
    snapshot = deepcopy(project.timeline)
    try:
        clip.source_range = otio.opentime.TimeRange(
            otio.opentime.RationalTime(source.start_time.value + start_frame, rate),
            otio.opentime.RationalTime(end_frame - start_frame, rate),
        )
        project.save()
    except Exception:
        project.timeline = snapshot
        raise


def ripple_delete_clip(project: Project, clip_id: str) -> None:
    """Delete one clip and close its timeline gap by shifting following items left."""
    track, index, _clip = _locate(project, clip_id)
    _assert_unlocked(track)
    if any(isinstance(item, otio.schema.Transition) for item in track):
        raise ValueError("track contains transitions; refusing to alter transition relationships")
    snapshot = deepcopy(project.timeline)
    try:
        del track[index]
        project.save()
    except Exception:
        project.timeline = snapshot
        raise


def snap_frame(frame: int, candidates: list[int] | tuple[int, ...], threshold: int) -> int:
    """Return the nearest snap candidate within threshold; ties choose earlier frame."""
    if type(frame) is not int or type(threshold) is not int or threshold < 0:
        raise ValueError("frame and non-negative threshold must be integers")
    if any(type(candidate) is not int for candidate in candidates):
        raise ValueError("snap candidates must be integer frames")
    eligible = [candidate for candidate in candidates if abs(candidate - frame) <= threshold]
    return min(eligible, key=lambda candidate: (abs(candidate - frame), candidate)) if eligible else frame


@dataclass
class TimelineSession:
    """Transactional editing facade with bounded, session-local undo and redo."""
    project: Project
    max_history: int = 100
    _undo: list[str] = field(default_factory=list, init=False, repr=False)
    _redo: list[str] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        if type(self.max_history) is not int or self.max_history < 1:
            raise ValueError("max_history must be a positive integer")
        if self.project.timeline is None:
            raise ValueError("project has no timeline")
        self._operations: dict[str, Callable[..., Any]] = {
            "add_track": add_track,
            "move_clip": move_clip,
            "move_clip_to_frame": move_clip_to_frame,
            "roll_edit": lambda project, track_index, left_index, delta: edit_track(project, track_index, nle_core.roll, left_index, delta),
            "slip_edit": lambda project, track_index, item_index, delta: edit_track(project, track_index, nle_core.slip, item_index, delta),
            "slide_edit": lambda project, track_index, item_index, delta: edit_track(project, track_index, nle_core.slide, item_index, delta),
            "nle_ripple_trim": lambda project, track_index, item_index, edge, delta: edit_track(project, track_index, nle_core.ripple_trim, item_index, edge, delta),
            "insert_edit": lambda project, track_index, at_frame, new_item: edit_track(project, track_index, nle_core.insert, at_frame, new_item),
            "overwrite_edit": lambda project, track_index, at_frame, new_item: edit_track(project, track_index, nle_core.overwrite, at_frame, new_item),
            "place_clip": place_clip,
            "ripple_delete_clip": ripple_delete_clip,
            "ripple_trim_clip": ripple_trim_clip,
            "set_track_audio_state": set_track_audio_state,
            "set_track_locked": set_track_locked,
            "set_track_visible": set_track_visible,
            "split_clip": split_clip,
            "trim_clip": trim_clip,
            "link_av": link_av,
            "unlink_av": unlink_av,
            "move_linked_av": move_linked_av,
            "trim_linked_av": trim_linked_av,
        }

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def apply(self, operation: str, *args: Any, **kwargs: Any) -> Any:
        """Run one allow-listed editing operation and record its prior state."""
        if operation not in self._operations:
            raise ValueError(f"unsupported timeline operation: {operation}")
        before = otio.adapters.write_to_string(self.project.timeline, "otio_json")
        result = self._operations[operation](self.project, *args, **kwargs)
        after = otio.adapters.write_to_string(self.project.timeline, "otio_json")
        if before != after:
            self._undo.append(before)
            if len(self._undo) > self.max_history:
                del self._undo[0]
            self._redo.clear()
        return result

    def _restore(self, payload: str) -> None:
        current = otio.adapters.write_to_string(self.project.timeline, "otio_json")
        restored = otio.adapters.read_from_string(payload, adapter_name="otio_json")
        if not isinstance(restored, otio.schema.Timeline):
            raise ValueError("history snapshot is not an OTIO timeline")
        self.project.timeline = restored
        try:
            self.project.save()
        except Exception:
            self.project.timeline = otio.adapters.read_from_string(
                current, adapter_name="otio_json"
            )
            raise

    def undo(self) -> bool:
        """Restore the previous timeline state; return False when history is empty."""
        if not self._undo:
            return False
        current = otio.adapters.write_to_string(self.project.timeline, "otio_json")
        target = self._undo.pop()
        try:
            self._restore(target)
        except Exception:
            self._undo.append(target)
            raise
        self._redo.append(current)
        return True

    def redo(self) -> bool:
        """Reapply the last undone timeline state; return False when empty."""
        if not self._redo:
            return False
        current = otio.adapters.write_to_string(self.project.timeline, "otio_json")
        target = self._redo.pop()
        try:
            self._restore(target)
        except Exception:
            self._redo.append(target)
            raise
        self._undo.append(current)
        if len(self._undo) > self.max_history:
            del self._undo[0]
        return True
