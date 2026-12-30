import opentimelineio as otio
import pytest

from filmtool.editor import add_track, ensure_clip_ids, move_clip, set_track_audio_state, set_track_locked, split_clip, timeline_inventory, trim_clip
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
