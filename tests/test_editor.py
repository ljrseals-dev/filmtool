import opentimelineio as otio
import pytest

from filmtool.editor import add_track, ensure_clip_ids, move_clip, move_clip_to_frame, place_clip, ripple_delete_clip, set_track_audio_state, set_track_visibility, set_track_locked, split_clip, timeline_inventory, trim_clip
from filmtool.project import Project


def make_clip(name, frames=100, fps=25):
    return otio.schema.Clip(
        name=name,
        media_reference=otio.schema.ExternalReference(target_url=f"/media/{name}.mov"),
        source_range=otio.opentime.TimeRange(
            otio.opentime.RationalTime(0, fps), otio.opentime.RationalTime(frames, fps)),
    )


def make_project(tmp_path):
    project = Project.create(tmp_path / "edit-project", fps=25)
    project.timeline.tracks[0].append(make_clip("first"))
    project.timeline.tracks[0].append(make_clip("second"))
    project.save()
    return project


def test_clip_ids_persist_and_are_unique(tmp_path):
    project = make_project(tmp_path)
    inventory = ensure_clip_ids(project)
    assert len(inventory) == 2
    assert inventory[0].clip_id != inventory[1].clip_id
    loaded = Project.load(project.root)
    assert [x.clip_id for x in timeline_inventory(loaded)] == [x.clip_id for x in inventory]


def test_split_preserves_source_ranges_and_assigns_new_identity(tmp_path):
    project = make_project(tmp_path)
    first = timeline_inventory(project)[0]
    left_id, right_id = split_clip(project, first.clip_id, 40)
    clips = [item for item in project.timeline.tracks[0] if isinstance(item, otio.schema.Clip)]
    assert [item.source_range.duration.value for item in clips] == [40, 60, 100]
    assert left_id == first.clip_id
    assert right_id != left_id
    assert len({item.metadata["filmtool"]["clip_id"] for item in clips}) == 3


def test_trim_uses_relative_frame_bounds(tmp_path):
    project = make_project(tmp_path)
    clip_id = timeline_inventory(project)[0].clip_id
    trim_clip(project, clip_id, 10, 70)
    clip = project.timeline.tracks[0][0]
    assert clip.source_range.start_time.value == 10
    assert clip.source_range.duration.value == 60


def test_move_between_compatible_tracks_and_reject_cross_kind(tmp_path):
    project = make_project(tmp_path)
    clip_id = timeline_inventory(project)[0].clip_id
    video_track = add_track(project, "V2", "video")
    audio_track = add_track(project, "A1", "audio")
    move_clip(project, clip_id, video_track, 0)
    assert project.timeline.tracks[video_track][0].name == "first"
    with pytest.raises(ValueError, match="video and audio"):
        move_clip(project, clip_id, audio_track, 0)


def test_locked_track_rejects_edits(tmp_path):
    project = make_project(tmp_path)
    clip_id = timeline_inventory(project)[0].clip_id
    set_track_locked(project, 0, True)
    with pytest.raises(PermissionError, match="locked"):
        trim_clip(project, clip_id, 0, 50)


def test_invalid_split_and_trim_are_rejected(tmp_path):
    project = make_project(tmp_path)
    clip_id = timeline_inventory(project)[0].clip_id
    with pytest.raises(ValueError):
        split_clip(project, clip_id, 100)
    with pytest.raises(ValueError):
        trim_clip(project, clip_id, 10, 101)



def test_track_audio_state_persists_and_validates(tmp_path):
    project = make_project(tmp_path)
    set_track_audio_state(project, 0, muted=True, solo=False)
    loaded = Project.load(project.root)
    settings = loaded.timeline.tracks[0].metadata["filmtool"]
    assert settings["muted"] is True
    assert settings["solo"] is False
    with pytest.raises(ValueError, match="boolean"):
        set_track_audio_state(project, 0, muted="yes")
    with pytest.raises(ValueError, match="at least one"):
        set_track_audio_state(project, 0)


def test_place_clip_at_absolute_frame_and_fill_gap(tmp_path):
    project = Project.create(tmp_path / "position-project", fps=25)
    clip_id = place_clip(project, make_clip("placed", frames=50), 0, 40)
    track = project.timeline.tracks[0]
    assert isinstance(track[0], otio.schema.Gap)
    assert track[0].duration().value == 40
    assert track[1].metadata["filmtool"]["clip_id"] == clip_id
    assert track[1].duration().rescaled_to(otio.opentime.RationalTime(1, 25)).value == 50


def test_place_clip_splits_gap_without_shifting_neighbors(tmp_path):
    project = Project.create(tmp_path / "gap-project", fps=25)
    project.timeline.tracks[0].append(
        otio.schema.Gap(duration=otio.opentime.RationalTime(100, 25))
    )
    project.save()
    place_clip(project, make_clip("inside-gap", frames=30), 0, 20)
    track = project.timeline.tracks[0]
    assert [type(item) for item in track] == [
        otio.schema.Gap, otio.schema.Clip, otio.schema.Gap
    ]
    assert [round(item.duration().value) for item in track] == [20, 30, 50]


def test_place_clip_allows_overlap_on_separate_track(tmp_path):
    project = make_project(tmp_path)
    second_track = add_track(project, "V2", "video")
    place_clip(project, make_clip("overlay", frames=40), second_track, 25)
    track = project.timeline.tracks[second_track]
    assert track[0].duration().value == 25
    assert track[1].name == "overlay"


def test_place_clip_rejects_collision_and_locked_track(tmp_path):
    project = make_project(tmp_path)
    with pytest.raises(ValueError, match="overlaps"):
        place_clip(project, make_clip("collision"), 0, 25)
    set_track_locked(project, 0, True)
    with pytest.raises(PermissionError, match="locked"):
        place_clip(project, make_clip("locked"), 0, 300)



def test_place_clip_at_start_of_gap_consumes_gap(tmp_path):
    project = Project.create(tmp_path / "gap-start-project", fps=25)
    project.timeline.tracks[0].append(
        otio.schema.Gap(duration=otio.opentime.RationalTime(100, 25))
    )
    project.save()
    place_clip(project, make_clip("gap-start", frames=40), 0, 0)
    track = project.timeline.tracks[0]
    assert isinstance(track[0], otio.schema.Clip)
    assert track[0].name == "gap-start"
    assert isinstance(track[1], otio.schema.Gap)
    assert track[1].duration().value == 60



def test_place_clip_refuses_to_rewire_existing_transitions(tmp_path):
    project = Project.create(tmp_path / "transition-project", fps=25)
    track = project.timeline.tracks[0]
    track.append(make_clip("left", frames=100))
    track.append(otio.schema.Transition(
        in_offset=otio.opentime.RationalTime(5, 25),
        out_offset=otio.opentime.RationalTime(5, 25),
    ))
    track.append(make_clip("right", frames=100))
    project.save()
    with pytest.raises(ValueError, match="contains transitions"):
        place_clip(project, make_clip("inserted"), 0, 0)



def test_move_clip_to_absolute_frame_preserves_other_positions(tmp_path):
    project = Project.create(tmp_path / "move-absolute", fps=25)
    first = make_clip("first", frames=50)
    second = make_clip("second", frames=60)
    project.timeline.tracks[0].append(first)
    project.timeline.tracks[0].append(second)
    project.save()
    ids = timeline_inventory(project)
    first_id, second_id = ids[0].clip_id, ids[1].clip_id

    move_clip_to_frame(project, first_id, 0, 120)
    track = project.timeline.tracks[0]
    assert isinstance(track[0], otio.schema.Gap)
    assert track[0].duration().value == 50
    assert track[1].metadata["filmtool"]["clip_id"] == second_id
    assert track[1].duration().value == 60
    assert isinstance(track[2], otio.schema.Gap)
    assert track[2].duration().value == 10
    assert track[3].metadata["filmtool"]["clip_id"] == first_id


def test_move_clip_to_other_track_preserves_source_gap_and_identity(tmp_path):
    project = make_project(tmp_path)
    first_id = timeline_inventory(project)[0].clip_id
    destination = add_track(project, "V2", "video")
    move_clip_to_frame(project, first_id, destination, 35)
    source = project.timeline.tracks[0]
    target = project.timeline.tracks[destination]
    assert isinstance(source[0], otio.schema.Gap)
    assert source[0].duration().value == 100
    assert target[0].duration().value == 35
    assert target[1].metadata["filmtool"]["clip_id"] == first_id


def test_move_clip_to_frame_collision_rolls_back(tmp_path):
    project = make_project(tmp_path)
    first_id = timeline_inventory(project)[0].clip_id
    before = otio.adapters.write_to_string(project.timeline, "otio_json")
    with pytest.raises(ValueError, match="overlaps"):
        move_clip_to_frame(project, first_id, 0, 150)
    after = otio.adapters.write_to_string(project.timeline, "otio_json")
    assert after == before



def test_place_clip_rejects_boundary_that_would_shift_existing_clip(tmp_path):
    project = make_project(tmp_path)
    before = otio.adapters.write_to_string(project.timeline, "otio_json")
    with pytest.raises(ValueError, match="overlaps an existing item"):
        place_clip(project, make_clip("boundary"), 0, 100)
    after = otio.adapters.write_to_string(project.timeline, "otio_json")
    assert after == before



def test_ripple_delete_removes_clip_and_closes_timeline_space(tmp_path):
    project = make_project(tmp_path)
    first_id = timeline_inventory(project)[0].clip_id
    deleted_frames = ripple_delete_clip(project, first_id)
    track = project.timeline.tracks[0]
    assert deleted_frames == 100
    assert [item.name for item in track if isinstance(item, otio.schema.Clip)] == ["second"]
    assert track.duration().value == 100
    assert Project.load(project.root).timeline.tracks[0].duration().value == 100


def test_ripple_delete_rejects_locked_or_malformed_track_metadata(tmp_path):
    project = make_project(tmp_path)
    first_id = timeline_inventory(project)[0].clip_id
    set_track_locked(project, 0, True)
    with pytest.raises(PermissionError, match="locked"):
        ripple_delete_clip(project, first_id)

    project = make_project(tmp_path / "malformed")
    first_id = timeline_inventory(project)[0].clip_id
    project.timeline.tracks[0].metadata["filmtool"] = "invalid"
    with pytest.raises(ValueError, match="invalid filmtool metadata"):
        ripple_delete_clip(project, first_id)


def test_ripple_delete_refuses_transition_track(tmp_path):
    project = Project.create(tmp_path / "ripple-transition", fps=25)
    track = project.timeline.tracks[0]
    track.append(make_clip("left", frames=50))
    track.append(otio.schema.Transition(
        in_offset=otio.opentime.RationalTime(5, 25),
        out_offset=otio.opentime.RationalTime(5, 25),
    ))
    track.append(make_clip("right", frames=50))
    project.save()
    clip_id = timeline_inventory(project)[0].clip_id
    with pytest.raises(ValueError, match="contains transitions"):
        ripple_delete_clip(project, clip_id)


def test_ripple_delete_rolls_back_when_project_save_fails(tmp_path, monkeypatch):
    project = make_project(tmp_path)
    clip_id = timeline_inventory(project)[0].clip_id
    before = otio.adapters.write_to_string(project.timeline, "otio_json")

    def fail_save():
        raise OSError("simulated persistence failure")

    monkeypatch.setattr(project, "save", fail_save)
    with pytest.raises(OSError, match="simulated persistence failure"):
        ripple_delete_clip(project, clip_id)
    after = otio.adapters.write_to_string(project.timeline, "otio_json")
    assert after == before


def test_move_clip_refuses_transition_relationship_changes(tmp_path):
    project = Project.create(tmp_path / "move-transition", fps=25)
    source = project.timeline.tracks[0]
    source.append(make_clip("left", frames=50))
    source.append(otio.schema.Transition(
        in_offset=otio.opentime.RationalTime(5, 25),
        out_offset=otio.opentime.RationalTime(5, 25),
    ))
    source.append(make_clip("right", frames=50))
    destination = add_track(project, "V2", "video")
    project.save()
    clip_id = timeline_inventory(project)[0].clip_id
    with pytest.raises(ValueError, match="source track contains transitions"):
        move_clip(project, clip_id, destination, 0)


def test_set_track_locked_rolls_back_when_project_save_fails(tmp_path, monkeypatch):
    project = make_project(tmp_path)
    before = dict(project.timeline.tracks[0].metadata)

    def fail_save():
        raise OSError("simulated persistence failure")

    monkeypatch.setattr(project, "save", fail_save)
    with pytest.raises(OSError, match="simulated persistence failure"):
        set_track_locked(project, 0, True)
    assert dict(project.timeline.tracks[0].metadata) == before


def test_video_track_visibility_persists_and_validates(tmp_path):
    project = make_project(tmp_path)
    set_track_visibility(project, 0, False)
    assert project.timeline.tracks[0].metadata["filmtool"]["visible"] is False
    loaded = Project.load(project.root)
    assert loaded.timeline.tracks[0].metadata["filmtool"]["visible"] is False
    with pytest.raises(ValueError, match="visible must be a boolean"):
        set_track_visibility(project, 0, 1)
    audio_index = add_track(project, "A1", "audio")
    with pytest.raises(ValueError, match="only to video tracks"):
        set_track_visibility(project, audio_index, False)



def test_set_track_visibility_rolls_back_when_project_save_fails(tmp_path, monkeypatch):
    project = make_project(tmp_path)
    before = dict(project.timeline.tracks[0].metadata)

    def fail_save():
        raise OSError("simulated persistence failure")

    monkeypatch.setattr(project, "save", fail_save)
    with pytest.raises(OSError, match="simulated persistence failure"):
        set_track_visibility(project, 0, False)
    assert dict(project.timeline.tracks[0].metadata) == before
