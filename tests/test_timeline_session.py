import opentimelineio as otio
import pytest

from filmtool.editor import timeline_inventory
from filmtool.project import Project
from filmtool.timeline_session import (
    TimelineSession,
    ripple_delete_clip,
    ripple_trim_clip,
    set_track_visible,
    snap_frame,
)


def make_clip(name, frames=100, fps=25):
    return otio.schema.Clip(
        name=name,
        media_reference=otio.schema.ExternalReference(target_url=f"/media/{name}.mov"),
        source_range=otio.opentime.TimeRange(
            otio.opentime.RationalTime(0, fps),
            otio.opentime.RationalTime(frames, fps),
        ),
    )


def make_project(tmp_path):
    project = Project.create(tmp_path / "timeline-session", fps=25)
    track = project.timeline.tracks[0]
    track.append(make_clip("first"))
    track.append(make_clip("second"))
    project.save()
    ids = timeline_inventory(project)
    return project, ids[0].clip_id, ids[1].clip_id


def timeline_start(track, index):
    return track.range_of_child(track[index]).start_time.value


def test_ripple_trim_shortens_clip_and_shifts_following_items(tmp_path):
    project, first_id, _second_id = make_project(tmp_path)
    ripple_trim_clip(project, first_id, 10, 70)
    track = project.timeline.tracks[0]
    assert track[0].source_range.start_time.value == 10
    assert track[0].duration().value == 60
    assert timeline_start(track, 1) == 60
    assert Project.load(project.root).timeline.tracks[0][1].name == "second"


def test_ripple_delete_removes_clip_and_closes_timeline_gap(tmp_path):
    project, first_id, _second_id = make_project(tmp_path)
    ripple_delete_clip(project, first_id)
    track = project.timeline.tracks[0]
    assert len(track) == 1
    assert track[0].name == "second"
    assert timeline_start(track, 0) == 0


def test_ripple_edits_reject_locked_tracks_without_mutation(tmp_path):
    project, first_id, _second_id = make_project(tmp_path)
    session = TimelineSession(project)
    session.apply("set_track_locked", 0, True)
    before = otio.adapters.write_to_string(project.timeline, "otio_json")
    with pytest.raises(PermissionError, match="locked"):
        session.apply("ripple_trim_clip", first_id, 10, 70)
    assert otio.adapters.write_to_string(project.timeline, "otio_json") == before


def test_undo_redo_restore_saved_timeline_and_clear_redo_on_new_edit(tmp_path):
    project, first_id, _second_id = make_project(tmp_path)
    session = TimelineSession(project, max_history=3)
    session.apply("ripple_trim_clip", first_id, 10, 70)
    assert project.timeline.tracks[0][0].duration().value == 60
    assert session.can_undo and not session.can_redo

    assert session.undo() is True
    assert project.timeline.tracks[0][0].duration().value == 100
    assert Project.load(project.root).timeline.tracks[0][0].duration().value == 100

    assert session.redo() is True
    assert project.timeline.tracks[0][0].duration().value == 60
    assert Project.load(project.root).timeline.tracks[0][0].duration().value == 60

    assert session.undo() is True
    session.apply("ripple_delete_clip", first_id)
    assert not session.can_redo
    assert session.undo() is True
    assert [item.name for item in project.timeline.tracks[0]] == ["first", "second"]


def test_undo_redo_empty_history_returns_false(tmp_path):
    project, _first_id, _second_id = make_project(tmp_path)
    session = TimelineSession(project)
    assert session.undo() is False
    assert session.redo() is False


def test_history_is_bounded(tmp_path):
    project, first_id, _second_id = make_project(tmp_path)
    session = TimelineSession(project, max_history=2)
    session.apply("trim_clip", first_id, 0, 90)
    session.apply("trim_clip", first_id, 0, 80)
    session.apply("trim_clip", first_id, 0, 70)
    assert session.undo() is True
    assert project.timeline.tracks[0][0].duration().value == 80
    assert session.undo() is True
    assert project.timeline.tracks[0][0].duration().value == 90
    assert session.undo() is False


def test_video_track_visibility_persists_and_does_not_delete_media(tmp_path):
    project, _first_id, _second_id = make_project(tmp_path)
    set_track_visible(project, 0, False)
    loaded = Project.load(project.root)
    assert loaded.timeline.tracks[0].metadata["filmtool"]["visible"] is False
    assert [item.name for item in loaded.timeline.tracks[0]] == ["first", "second"]
    with pytest.raises(ValueError, match="boolean"):
        set_track_visible(project, 0, "hidden")


def test_visibility_and_ripple_edit_can_be_undone(tmp_path):
    project, _first_id, _second_id = make_project(tmp_path)
    session = TimelineSession(project)
    session.apply("set_track_visible", 0, False)
    assert project.timeline.tracks[0].metadata["filmtool"]["visible"] is False
    session.undo()
    assert "visible" not in project.timeline.tracks[0].metadata.get("filmtool", {})


@pytest.mark.parametrize(
    "frame,candidates,threshold,expected",
    [
        (10, [8, 12], 2, 8),  # deterministic earlier-frame tie break
        (10, [7, 11, 15], 1, 11),
        (10, [7, 15], 2, 10),  # no candidate within threshold
        (0, [-1, 2], 1, -1),
    ],
)
def test_frame_snapping(frame, candidates, threshold, expected):
    assert snap_frame(frame, candidates, threshold) == expected


def test_frame_snapping_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        snap_frame(1.5, [1, 2], 1)
    with pytest.raises(ValueError):
        snap_frame(1, [1, 2], -1)
    with pytest.raises(ValueError):
        snap_frame(1, [1, 2.5], 1)


def test_session_rejects_unknown_operations(tmp_path):
    project, _first_id, _second_id = make_project(tmp_path)
    with pytest.raises(ValueError, match="unsupported"):
        TimelineSession(project).apply("run_arbitrary_callback")


def test_hidden_video_track_is_excluded_from_render_graph(tmp_path):
    from filmtool.editor import add_track
    from filmtool.flattener import flatten_timeline

    project, _first_id, _second_id = make_project(tmp_path)
    upper_index = add_track(project, "V2", "video")
    project.timeline.tracks[upper_index].append(make_clip("upper"))
    project.save()
    set_track_visible(project, 0, False)

    graph = flatten_timeline(project.timeline, 25, 64, 36, project_dir=project.root)
    input_values = [item.value for item in graph.inputs if item.kind == "file"]
    assert not any(value.endswith("first.mov") or value.endswith("second.mov") for value in input_values)
    assert any(value.endswith("upper.mov") for value in input_values)


def test_hidden_track_visibility_metadata_fails_closed(tmp_path):
    from filmtool.flattener import flatten_timeline

    project, _first_id, _second_id = make_project(tmp_path)
    project.timeline.tracks[0].metadata["filmtool"] = {"visible": "false"}
    with pytest.raises(ValueError, match="visible metadata must be a boolean"):
        flatten_timeline(project.timeline, 25, 64, 36, project_dir=project.root)
