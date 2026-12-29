"""Validated, preview-first edit proposals.

Only reorder_clips and trim_clip are currently executable. Other proposal
kinds are validated and previewable but remain advisory until a dedicated
project operation and undo implementation exists. Calling apply_edit_plan with
approved=True is the explicit user-approval boundary.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Mapping
import uuid


SUPPORTED_KINDS = {
    "reorder_clips", "trim_clip", "scene_group", "subtitle_correction",
    "transition", "audio_adjustment", "color_adjustment", "shot_recommendation",
}
EXECUTABLE_KINDS = {"reorder_clips", "trim_clip"}


@dataclass
class UndoToken:
    timeline_snapshot: Any
    project_root: str
    applied_operations: int
    snapshot_path: str
    history_path: str
    event_id: str


def _read_history(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("edit history file is malformed")
    return data


def _write_history(path: Path, entries: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def load_latest_undo_token(project: Any) -> UndoToken | None:
    """Recover the latest still-applied edit snapshot after an application restart."""
    history_path = Path(project.root) / ".filmtool" / "edit_history.json"
    entries = _read_history(history_path)
    event = next((item for item in reversed(entries) if item.get("status") in ("applied", "pending")), None)
    if event is None:
        return None
    import opentimelineio as otio
    snapshot_path = Path(project.root) / event["undo_snapshot"]
    if not snapshot_path.is_file():
        raise FileNotFoundError("recorded undo snapshot is missing")
    snapshot = otio.adapters.read_from_file(str(snapshot_path))
    return UndoToken(
        snapshot, str(project.root), int(event["applied_operations"]),
        str(snapshot_path), str(history_path), event["id"],
    )


def validate_edit_plan(payload: Mapping[str, Any], project: Any | None = None) -> dict[str, Any]:
    if not isinstance(payload, Mapping) or set(payload) - {"schema_version", "summary", "operations"}:
        raise ValueError("edit plan must contain only schema_version, summary and operations")
    if payload.get("schema_version") != "1.0":
        raise ValueError("unsupported edit plan schema_version")
    summary = payload.get("summary")
    operations = payload.get("operations")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("summary must be non-empty text")
    if not isinstance(operations, list) or not operations:
        raise ValueError("operations must be a non-empty array")
    normalized = []
    for index, item in enumerate(operations):
        if not isinstance(item, Mapping):
            raise ValueError(f"operation {index} must be an object")
        kind = item.get("kind")
        if kind not in SUPPORTED_KINDS:
            raise ValueError(f"operation {index} has unsupported kind")
        if not isinstance(item.get("rationale"), str) or not item["rationale"].strip():
            raise ValueError(f"operation {index} requires rationale")
        if kind == "reorder_clips":
            if set(item) != {"kind", "track", "clip_names", "rationale"}:
                raise ValueError("reorder_clips has unexpected or missing fields")
            if not isinstance(item["track"], str) or not item["track"]:
                raise ValueError("reorder_clips.track is required")
            names = item["clip_names"]
            if not isinstance(names, list) or not names or any(not isinstance(n, str) or not n for n in names):
                raise ValueError("clip_names must be a non-empty string array")
            if len(names) != len(set(names)):
                raise ValueError("clip_names must be unique")
        elif kind == "trim_clip":
            if set(item) != {"kind", "clip_name", "start_frame", "duration_frames", "rationale"}:
                raise ValueError("trim_clip has unexpected or missing fields")
            if not isinstance(item["clip_name"], str) or not item["clip_name"]:
                raise ValueError("trim_clip.clip_name is required")
            for key in ("start_frame", "duration_frames"):
                if type(item[key]) is not int or item[key] < 0:
                    raise ValueError(f"{key} must be a non-negative integer")
            if item["duration_frames"] < 1:
                raise ValueError("duration_frames must be positive")
        else:
            if set(item) != {"kind", "target", "proposal", "rationale"}:
                raise ValueError(f"{kind} requires target, proposal and rationale only")
            if not isinstance(item["target"], str) or not item["target"]:
                raise ValueError(f"{kind}.target is required")
            if not isinstance(item["proposal"], (str, dict, list)):
                raise ValueError(f"{kind}.proposal must be structured text or data")
        normalized.append(dict(item))
    if project is not None:
        _validate_targets(normalized, project)
    return {"schema_version": "1.0", "summary": summary, "operations": normalized}


def _tracks(project: Any) -> dict[str, Any]:
    if project.timeline is None:
        raise ValueError("project has no timeline")
    names = [track.name for track in project.timeline.tracks]
    if len(names) != len(set(names)):
        raise ValueError("track names must be unique for edit-plan targeting")
    return {track.name: track for track in project.timeline.tracks}


def _validate_targets(operations: list[dict[str, Any]], project: Any) -> None:
    tracks = _tracks(project)
    clips = {}
    for track in project.timeline.tracks:
        for clip in track:
            name = getattr(clip, "name", "")
            if name:
                if name in clips:
                    raise ValueError(f"clip name is ambiguous: {name}")
                clips[name] = clip
    for op in operations:
        if op["kind"] == "reorder_clips":
            if op["track"] not in tracks:
                raise ValueError(f"unknown track: {op['track']}")
            track = tracks[op["track"]]
            actual = [getattr(c, "name", "") for c in track]
            if any(not name for name in actual) or set(actual) != set(op["clip_names"]) or len(actual) != len(op["clip_names"]):
                raise ValueError("reorder list must name every item on the target track exactly once")
        elif op["kind"] == "trim_clip":
            if op["clip_name"] not in clips:
                raise ValueError(f"unknown or ambiguous clip: {op['clip_name']}")


def preview_edit_plan(payload: Mapping[str, Any], project: Any) -> dict[str, Any]:
    plan = validate_edit_plan(payload, project)
    return {
        "summary": plan["summary"],
        "operations": plan["operations"],
        "executable": all(op["kind"] in EXECUTABLE_KINDS for op in plan["operations"]),
        "requires_explicit_approval": True,
        "project_mutated": False,
    }


def apply_edit_plan(payload: Mapping[str, Any], project: Any, *, approved: bool = False) -> UndoToken:
    if approved is not True:
        raise PermissionError("explicit user approval is required")
    plan = validate_edit_plan(payload, project)
    unsupported = [op["kind"] for op in plan["operations"] if op["kind"] not in EXECUTABLE_KINDS]
    if unsupported:
        raise NotImplementedError("advisory-only operation kinds: " + ", ".join(sorted(set(unsupported))))
    _validate_targets(plan["operations"], project)
    import opentimelineio as otio
    snapshot = deepcopy(project.timeline)
    event_id = str(uuid.uuid4())
    metadata_dir = Path(project.root) / ".filmtool"
    snapshot_path = metadata_dir / "undo" / f"{event_id}.otio"
    history_path = metadata_dir / "edit_history.json"
    snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    otio.adapters.write_to_file(snapshot, str(snapshot_path))
    entries = _read_history(history_path)
    event = {
        "id": event_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "summary": plan["summary"],
        "operations": plan["operations"],
        "status": "pending",
        "applied_operations": len(plan["operations"]),
        "undo_snapshot": str(snapshot_path.relative_to(project.root)),
    }
    entries.append(event)
    _write_history(history_path, entries)
    try:
        tracks = _tracks(project)
        clips = {clip.name: clip for track in project.timeline.tracks for clip in track}
        for op in plan["operations"]:
            if op["kind"] == "reorder_clips":
                track = tracks[op["track"]]
                ordered = {clip.name: clip for clip in track}
                for _ in range(len(track)):
                    del track[0]
                for name in op["clip_names"]:
                    track.append(ordered[name])
            elif op["kind"] == "trim_clip":
                clip = clips[op["clip_name"]]
                rate = clip.source_range.start_time.rate
                available = getattr(clip.media_reference, "available_range", None)
                end_frame = op["start_frame"] + op["duration_frames"]
                if available is not None:
                    lower = available.start_time.value
                    upper = lower + available.duration.value
                    if op["start_frame"] < lower or end_frame > upper:
                        raise ValueError("trim exceeds the source media available range")
                from opentimelineio.opentime import RationalTime
                clip.source_range = type(clip.source_range)(
                    RationalTime(op["start_frame"], rate),
                    RationalTime(op["duration_frames"], rate),
                )
        project.save()
        event["status"] = "applied"
        _write_history(history_path, entries)
    except Exception as exc:
        project.timeline = snapshot
        event["status"] = "failed"
        event["failure"] = str(exc)
        event["failed_at"] = datetime.now(timezone.utc).isoformat()
        _write_history(history_path, entries)
        raise
    return UndoToken(
        snapshot, str(project.root), len(plan["operations"]),
        str(snapshot_path), str(history_path), event_id,
    )


def undo_edit_plan(token: UndoToken, project: Any) -> None:
    if not isinstance(token, UndoToken) or token.project_root != str(project.root):
        raise ValueError("undo token does not belong to this project")
    history_path = Path(token.history_path)
    entries = _read_history(history_path)
    event = next((item for item in entries if item.get("id") == token.event_id), None)
    if event is None or event.get("status") not in ("applied", "pending"):
        raise ValueError("edit history entry is missing or no longer applied")
    project.timeline = deepcopy(token.timeline_snapshot)
    project.save()
    event["status"] = "undone"
    event["undone_at"] = datetime.now(timezone.utc).isoformat()
    _write_history(history_path, entries)
