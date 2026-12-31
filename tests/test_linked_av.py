"""Regression tests for explicit linked audio/video editing."""
import opentimelineio as otio
import pytest

from filmtool.editor import timeline_inventory
from filmtool.project import Project
from filmtool.timeline_session import TimelineSession
from filmtool.linked import linked_clip_ids


def _clip(name, fps=24, duration=48):
    return otio.schema.Clip(
        name=name,
        media_reference=otio.schema.ExternalReference(target_url=f"/media/{name}.mov"),
        source_range=otio.opentime.TimeRange(
            otio.opentime.RationalTime(0, fps),
            otio.opentime.RationalTime(duration, fps),
        ),
    )


def _project(tmp_path):
    p = Project.create(tmp_path / "linked-av", fps=24)
    video = p.timeline.tracks[0]
    audio = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)
    p.timeline.tracks.append(audio)
    video.append(_clip("picture"))
    video.append(otio.schema.Gap(duration=otio.opentime.RationalTime(60, 24)))
    audio.append(otio.schema.Gap(duration=otio.opentime.RationalTime(12, 24)))
    audio.append(_clip("sound"))
    audio.append(otio.schema.Gap(duration=otio.opentime.RationalTime(60, 24)))
    p.save()
    ids = timeline_inventory(p)
    return p, ids[0].clip_id, ids[1].clip_id


def _start(track, index):
    return round(sum(x.duration().rescaled_to(otio.opentime.RationalTime(1, 24)).value for x in list(track)[:index]))


def test_link_av_persists_sync_offset_and_unlink_is_non_destructive(tmp_path):
    from filmtool.linked import link_av, unlink_av
    p, video_id, audio_id = _project(tmp_path)
    group = link_av(p, video_id, audio_id)
    assert linked_clip_ids(p, video_id) == (video_id, audio_id)
    loaded = Project.load(p.root)
    assert linked_clip_ids(loaded, video_id) == (video_id, audio_id)
    assert group == loaded.timeline.tracks[0][0].metadata["filmtool"]["av_link"]["group_id"]
    before = [len(t) for t in loaded.timeline.tracks]
    unlink_av(loaded, video_id)
    assert linked_clip_ids(loaded, video_id) == (video_id,)
    assert [len(t) for t in loaded.timeline.tracks] == before


def test_linked_move_preserves_audio_video_offset_and_undo_redo(tmp_path):
    from filmtool.linked import link_av
    p, video_id, audio_id = _project(tmp_path)
    link_av(p, video_id, audio_id)
    session = TimelineSession(p)
    session.apply("move_linked_av", video_id, 10)
    video = p.timeline.tracks[0]
    audio = p.timeline.tracks[1]
    vi = next(i for i, x in enumerate(video) if isinstance(x, otio.schema.Clip))
    ai = next(i for i, x in enumerate(audio) if isinstance(x, otio.schema.Clip))
    assert _start(audio, ai) - _start(video, vi) == 12
    assert _start(video, vi) == 10
    assert session.undo()
    video = p.timeline.tracks[0]
    assert _start(video, next(i for i, x in enumerate(video) if isinstance(x, otio.schema.Clip))) == 0
    assert session.redo()
    video = p.timeline.tracks[0]
    audio = p.timeline.tracks[1]
    assert _start(video, next(i for i, x in enumerate(video) if isinstance(x, otio.schema.Clip))) == 10
    assert _start(audio, next(i for i, x in enumerate(audio) if isinstance(x, otio.schema.Clip))) == 22


def test_linked_move_earlier_rejects_before_frame_zero_without_mutation(tmp_path):
    from filmtool.linked import link_av
    p, video_id, audio_id = _project(tmp_path)
    link_av(p, video_id, audio_id)
    before = otio.adapters.write_to_string(p.timeline, "otio_json")
    with pytest.raises(ValueError, match="before frame zero"):
        TimelineSession(p).apply("move_linked_av", video_id, -1)
    assert otio.adapters.write_to_string(p.timeline, "otio_json") == before


def test_linked_trim_changes_both_streams_atomically(tmp_path):
    from filmtool.linked import link_av
    p, video_id, audio_id = _project(tmp_path)
    link_av(p, video_id, audio_id)
    TimelineSession(p).apply("trim_linked_av", video_id, 4, 40)
    assert next(x for x in p.timeline.tracks[0] if isinstance(x, otio.schema.Clip)).duration().value == 36
    assert next(x for x in p.timeline.tracks[1] if isinstance(x, otio.schema.Clip)).duration().value == 36
    loaded_audio = Project.load(p.root).timeline.tracks[1]
    assert next(x for x in loaded_audio if isinstance(x, otio.schema.Clip)).duration().value == 36


def test_linked_move_rejects_locked_partner_without_partial_mutation(tmp_path):
    from filmtool.linked import link_av
    p, video_id, _audio_id = _project(tmp_path)
    link_av(p, video_id, _audio_id)
    session = TimelineSession(p)
    session.apply("set_track_locked", 1, True)
    before = otio.adapters.write_to_string(p.timeline, "otio_json")
    with pytest.raises(PermissionError, match="locked"):
        session.apply("move_linked_av", video_id, 3)
    assert otio.adapters.write_to_string(p.timeline, "otio_json") == before


def test_link_av_rejects_duration_mismatch_without_mutation(tmp_path):
    from filmtool.linked import link_av
    p, video_id, audio_id = _project(tmp_path)
    audio_clip = next(x for x in p.timeline.tracks[1] if isinstance(x, otio.schema.Clip))
    audio_clip.source_range = otio.opentime.TimeRange(
        otio.opentime.RationalTime(0, 24), otio.opentime.RationalTime(30, 24))
    before = otio.adapters.write_to_string(p.timeline, "otio_json")
    with pytest.raises(ValueError, match="equal durations"):
        link_av(p, video_id, audio_id)
    assert otio.adapters.write_to_string(p.timeline, "otio_json") == before
