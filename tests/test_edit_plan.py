"""Tests for validated and reversible structured edit proposals."""
from pathlib import Path

import opentimelineio as otio
import pytest

from filmtool.edit_plan import (
    apply_edit_plan, preview_edit_plan, undo_edit_plan, validate_edit_plan,
    load_latest_undo_token,
)


class FakeProject:
    def __init__(self, root):
        self.root = Path(root)
        self.timeline = otio.schema.Timeline(name="test")
        track = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
        for name in ("A", "B"):
            track.append(otio.schema.Clip(
                name=name,
                media_reference=otio.schema.ExternalReference(target_url=f"file:///{name}.mov"),
                source_range=otio.opentime.TimeRange(
                    otio.opentime.RationalTime(0, 24),
                    otio.opentime.RationalTime(48, 24),
                ),
            ))
        self.timeline.tracks.append(track)
        self.saves = 0

    def save(self):
        self.saves += 1


def test_preview_does_not_mutate_project(tmp_path):
    project = FakeProject(tmp_path)
    plan = {"schema_version": "1.0", "summary": "Reorder", "operations": [{
        "kind": "reorder_clips", "track": "V1", "clip_names": ["B", "A"],
        "rationale": "Improve chronology",
    }]}
    preview = preview_edit_plan(plan, project)
    assert preview["requires_explicit_approval"] is True
    assert preview["project_mutated"] is False
    assert [clip.name for clip in project.timeline.tracks[0]] == ["A", "B"]


def test_apply_requires_explicit_approval_and_undo_restores(tmp_path):
    project = FakeProject(tmp_path)
    plan = {"schema_version": "1.0", "summary": "Reorder", "operations": [{
        "kind": "reorder_clips", "track": "V1", "clip_names": ["B", "A"],
        "rationale": "Improve chronology",
    }]}
    with pytest.raises(PermissionError):
        apply_edit_plan(plan, project)
    token = apply_edit_plan(plan, project, approved=True)
    assert [clip.name for clip in project.timeline.tracks[0]] == ["B", "A"]
    undo_edit_plan(token, project)
    assert [clip.name for clip in project.timeline.tracks[0]] == ["A", "B"]


def test_trim_is_validated_and_applied(tmp_path):
    project = FakeProject(tmp_path)
    plan = {"schema_version": "1.0", "summary": "Trim", "operations": [{
        "kind": "trim_clip", "clip_name": "A", "start_frame": 12,
        "duration_frames": 24, "rationale": "Remove dead air",
    }]}
    token = apply_edit_plan(plan, project, approved=True)
    clip = project.timeline.tracks[0][0]
    assert clip.source_range.start_time.value == 12
    assert clip.source_range.duration.value == 24
    undo_edit_plan(token, project)
    assert project.timeline.tracks[0][0].source_range.start_time.value == 0


def test_advisory_operations_are_previewable_but_not_applicable(tmp_path):
    project = FakeProject(tmp_path)
    plan = {"schema_version": "1.0", "summary": "Subtitle proposal", "operations": [{
        "kind": "subtitle_correction", "target": "caption-1",
        "proposal": {"text": "Corrected text"}, "rationale": "Typo",
    }]}
    assert preview_edit_plan(plan, project)["executable"] is False
    with pytest.raises(NotImplementedError):
        apply_edit_plan(plan, project, approved=True)


def test_malformed_and_ambiguous_plans_fail_closed(tmp_path):
    project = FakeProject(tmp_path)
    with pytest.raises(ValueError):
        validate_edit_plan({"schema_version": "2.0", "summary": "x", "operations": []}, project)
    bad = {"schema_version": "1.0", "summary": "Reorder", "operations": [{
        "kind": "reorder_clips", "track": "V1", "clip_names": ["A"],
        "rationale": "incomplete",
    }]}
    with pytest.raises(ValueError):
        validate_edit_plan(bad, project)



def test_undo_snapshot_and_history_survive_application_restart(tmp_path):
    project = FakeProject(tmp_path)
    plan = {"schema_version": "1.0", "summary": "Persisted reorder", "operations": [{
        "kind": "reorder_clips", "track": "V1", "clip_names": ["B", "A"],
        "rationale": "Test persistent recovery",
    }]}
    apply_edit_plan(plan, project, approved=True)
    recovered = load_latest_undo_token(project)
    assert recovered is not None
    assert Path(recovered.snapshot_path).is_file()
    undo_edit_plan(recovered, project)
    assert [clip.name for clip in project.timeline.tracks[0]] == ["A", "B"]
    history = (tmp_path / ".filmtool" / "edit_history.json").read_text()
    assert '"status": "undone"' in history



def test_undo_can_walk_back_multiple_applied_plans(tmp_path):
    project = FakeProject(tmp_path)
    reorder = {"schema_version": "1.0", "summary": "Reorder", "operations": [{
        "kind": "reorder_clips", "track": "V1", "clip_names": ["B", "A"],
        "rationale": "Chronology",
    }]}
    trim = {"schema_version": "1.0", "summary": "Trim", "operations": [{
        "kind": "trim_clip", "clip_name": "B", "start_frame": 8,
        "duration_frames": 16, "rationale": "Remove dead air",
    }]}
    apply_edit_plan(reorder, project, approved=True)
    apply_edit_plan(trim, project, approved=True)
    latest = load_latest_undo_token(project)
    undo_edit_plan(latest, project)
    previous = load_latest_undo_token(project)
    assert previous is not None
    undo_edit_plan(previous, project)
    assert [clip.name for clip in project.timeline.tracks[0]] == ["A", "B"]
    assert project.timeline.tracks[0][1].source_range.start_time.value == 0
