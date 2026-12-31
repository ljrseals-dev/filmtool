""""TimelineSession integration tests for the six frame-exact NLE operations."""
import opentimelineio as otio
import pytest

from filmtool.editor import timeline_inventory
from filmtool.nle_core import Item
from filmtool.project import Project
from filmtool.timeline_session import TimelineSession


def clip(name, start=0, duration=20, fps=24):
    return otio.schema.Clip(
        name=name,
        media_reference=otio.schema.ExternalReference(
            target_url=f"/media/{name}.mov",
            available_range=otio.opentime.TimeRange(
                otio.opentime.RationalTime(0, fps),
                otio.opentime.RationalTime(200, fps),
            ),
        ),
        source_range=otio.opentime.TimeRange(
            otio.opentime.RationalTime(start, fps),
            otio.opentime.RationalTime(duration, fps),
        ),
    )


def project_with_track(tmp_path):
    project = Project.create(tmp_path / "nle-session", fps=24)
    track = project.timeline.tracks[0]
    track.append(clip("a"))
    track.append(clip("b"))
    track.append(clip("c"))
    project.save()
    return project


def test_session_roll_slip_slide_and_ripple_trim_are_undoable(tmp_path):
    project = project_with_track(tmp_path)
    session = TimelineSession(project)

    session.apply("roll_edit", 0, 0, 2)
    assert [item.duration().value for item in project.timeline.tracks[0]] == [22, 18, 20]
    assert session.undo()
    assert [item.duration().value for item in project.timeline.tracks[0]] == [20, 20, 20]
    assert session.redo()

    session.apply("slip_edit", 0, 0, 3)
    assert project.timeline.tracks[0][0].source_range.start_time.value == 3
    assert session.undo()
    assert project.timeline.tracks[0][0].source_range.start_time.value == 0

    session.apply("slide_edit", 0, 1, 2)
    # Sliding the middle clip extends its left neighbour and shortens its right.
    assert [item.duration().value for item in project.timeline.tracks[0]] == [24, 18, 18]
    assert session.undo()
    # Undo restores the state after the earlier roll edit.
    assert [item.duration().value for item in project.timeline.tracks[0]] == [22, 18, 20]

    # Ripple trim is applied to the post-roll state because slide was undone.
    session.apply("nle_ripple_trim", 0, 1, "tail", -4)
    assert [item.duration().value for item in project.timeline.tracks[0]] == [22, 14, 20]
    assert session.undo()
    assert [item.duration().value for item in project.timeline.tracks[0]] == [22, 18, 20]
    assert session.redo()
    assert [item.duration().value for item in project.timeline.tracks[0]] == [22, 14, 20]


@pytest.mark.parametrize("operation", ["roll_edit", "slip_edit", "slide_edit", "nle_ripple_trim"])
def test_session_nle_edits_reject_locked_tracks_without_mutation(tmp_path, operation):
    project = project_with_track(tmp_path)
    session = TimelineSession(project)
    session.apply("set_track_locked", 0, True)
    before = otio.adapters.write_to_string(project.timeline, "otio_json")
    with pytest.raises(PermissionError, match="locked"):
        if operation == "roll_edit":
            session.apply(operation, 0, 0, 1)
        elif operation == "nle_ripple_trim":
            session.apply(operation, 0, 1, "tail", -1)
        else:
            session.apply(operation, 0, 1, 1)
    assert otio.adapters.write_to_string(project.timeline, "otio_json") == before


def test_session_insert_and_overwrite_are_undoable(tmp_path):
    project = project_with_track(tmp_path)
    session = TimelineSession(project)
    new_clip = clip("inserted", start=10, duration=5)
    new_item = Item(5, 10, new_clip, (0, 200))

    session.apply("insert_edit", 0, 10, new_item)
    assert [item.name for item in project.timeline.tracks[0]] == ["a", "inserted", "a", "b", "c"]
    assert session.undo()
    assert [item.name for item in project.timeline.tracks[0]] == ["a", "b", "c"]

    session.apply("overwrite_edit", 0, 10, new_item)
    assert [item.name for item in project.timeline.tracks[0]] == ["a", "inserted", "a", "b", "c"]
    assert project.timeline.tracks[0][1].duration().value == 5
    assert session.undo()
    assert [item.name for item in project.timeline.tracks[0]] == ["a", "b", "c"]


def test_nle_adapter_rejects_transition_track_without_mutation(tmp_path):
    project = project_with_track(tmp_path)
    track = project.timeline.tracks[0]
    track.insert(1, otio.schema.Transition(
        in_offset=otio.opentime.RationalTime(2, 24),
        out_offset=otio.opentime.RationalTime(2, 24),
        transition_type=otio.schema.TransitionTypes.SMPTE_Dissolve,
    ))
    project.save()
    session = TimelineSession(project)
    before = otio.adapters.write_to_string(project.timeline, "otio_json")
    with pytest.raises(ValueError, match="transitions or nested items"):
        session.apply("slip_edit", 0, 0, 1)
    assert otio.adapters.write_to_string(project.timeline, "otio_json") == before
