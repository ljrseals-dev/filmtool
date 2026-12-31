"""Desktop integration tests for linked audio/video timeline controls."""
import tkinter as tk

import opentimelineio as otio
import pytest

from filmtool.editor import timeline_inventory
from filmtool.linked import linked_clip_ids
from filmtool.project import Project
from filmtool_ui.timeline import TimelinePanel


def _make_project(tmp_path):
    project = Project.create(tmp_path / "desktop-linked", fps=24)
    video = project.timeline.tracks[0]
    video.append(otio.schema.Clip(
        name="picture",
        media_reference=otio.schema.ExternalReference(target_url="/media/picture.mov"),
        source_range=otio.opentime.TimeRange(
            otio.opentime.RationalTime(0, 24), otio.opentime.RationalTime(48, 24)
        ),
    ))
    audio = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)
    audio.append(otio.schema.Clip(
        name="sound",
        media_reference=otio.schema.ExternalReference(target_url="/media/sound.wav"),
        source_range=otio.opentime.TimeRange(
            otio.opentime.RationalTime(0, 24), otio.opentime.RationalTime(48, 24)
        ),
    ))
    project.timeline.tracks.append(audio)
    project.save()
    return project


def _panel(tmp_path):
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    project = _make_project(tmp_path)
    panel = TimelinePanel(root)
    panel.pack()
    panel.set_project(project)
    return root, project, panel


def test_desktop_link_button_applies_and_persists_av_association(tmp_path):
    root, project, panel = _panel(tmp_path)
    try:
        video_id, audio_id = [entry.clip_id for entry in timeline_inventory(project)]
        panel.selected_clip_ids = [audio_id, video_id]
        panel.selected_clip_id = audio_id
        panel.link_selected_av()
        assert linked_clip_ids(Project.load(project.root), video_id) == (video_id, audio_id)
        assert "linked" in panel.status.cget("text").lower()
        assert panel.session.can_undo
    finally:
        root.destroy()


def test_desktop_unlink_button_preserves_clip_placement(tmp_path):
    from filmtool.linked import link_av

    root, project, panel = _panel(tmp_path)
    try:
        video_id, audio_id = [entry.clip_id for entry in timeline_inventory(project)]
        link_av(project, video_id, audio_id)
        panel.selected_clip_id = video_id
        panel.selected_clip_ids = [video_id]
        panel.unlink_selected_av()
        loaded = Project.load(project.root)
        assert linked_clip_ids(loaded, video_id) == (video_id,)
        assert len(loaded.timeline.tracks[0]) == len(project.timeline.tracks[0])
        assert "removed" in panel.status.cget("text").lower()
    finally:
        root.destroy()
