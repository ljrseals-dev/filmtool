"""Desktop timeline integration tests for session-backed editing controls."""
import os
import tkinter as tk

import opentimelineio as otio
import pytest

from filmtool import Project
from filmtool.editor import timeline_inventory
from filmtool_ui.timeline import TimelinePanel


pytestmark = pytest.mark.skipif(
    not os.environ.get("DISPLAY"),
    reason="Tk desktop test requires a display server (Xvfb in CI)",
)


def _clip(name, frames=48, fps=24):
    return otio.schema.Clip(
        name=name,
        media_reference=otio.schema.ExternalReference(target_url=f"/media/{name}.mov"),
        source_range=otio.opentime.TimeRange(
            otio.opentime.RationalTime(0, fps),
            otio.opentime.RationalTime(frames, fps),
        ),
    )


def test_timeline_panel_undo_redo_ripple_delete_and_visibility(tmp_path):
    root = tk.Tk()
    root.withdraw()
    try:
        project = Project.create(tmp_path / "timeline-ui")
        track = project.timeline.tracks[0]
        track.append(_clip("first"))
        track.append(_clip("second"))
        project.save()

        panel = TimelinePanel(root)
        panel.pack(fill="both", expand=True)
        panel.set_project(project)
        first_id = timeline_inventory(project)[0].clip_id
        panel.selected_clip_id = first_id
        panel.refresh()

        panel.ripple_delete_selected()
        assert [entry.name for entry in timeline_inventory(project)] == ["second"]
        assert panel.session.can_undo
        panel.undo()
        assert [entry.name for entry in timeline_inventory(project)] == ["first", "second"]
        assert panel.session.can_redo
        panel.redo()
        assert [entry.name for entry in timeline_inventory(project)] == ["second"]

        panel.undo()
        first_id = timeline_inventory(project)[0].clip_id
        panel.selected_clip_id = first_id
        panel.refresh()
        panel.toggle_visibility()
        assert project.timeline.tracks[0].metadata["filmtool"]["visible"] is False
        panel.undo()
        assert project.timeline.tracks[0].metadata.get("filmtool", {}).get("visible", True) is True
        panel.redo()
        assert project.timeline.tracks[0].metadata["filmtool"]["visible"] is False
    finally:
        root.destroy()


def test_track_mute_solo_are_undoable_and_persisted(tmp_path):
    from filmtool.editor import add_track

    root = tk.Tk()
    root.withdraw()
    try:
        project = Project.create(tmp_path / "timeline-audio-ui")
        audio_index = add_track(project, "A1", "audio")
        project.timeline.tracks[audio_index].append(_clip("voice"))
        project.save()

        panel = TimelinePanel(root)
        panel.pack(fill="both", expand=True)
        panel.set_project(project)
        audio_id = next(
            item.clip_id for item in timeline_inventory(project)
            if item.name == "voice"
        )
        panel.selected_clip_id = audio_id
        panel.refresh()

        panel.toggle_mute()
        assert panel.status.cget("text") == "Track mute state updated."
        assert project.timeline.tracks[audio_index].metadata["filmtool"]["muted"] is True
        assert panel.session.can_undo
        panel.undo()
        assert project.timeline.tracks[audio_index].metadata.get("filmtool", {}).get("muted", False) is False
        panel.redo()
        assert project.timeline.tracks[audio_index].metadata["filmtool"]["muted"] is True

        panel.toggle_solo()
        assert project.timeline.tracks[audio_index].metadata["filmtool"]["solo"] is True
        panel.undo()
        assert project.timeline.tracks[audio_index].metadata.get("filmtool", {}).get("solo", False) is False

        reopened = Project.load(project.root)
        settings = reopened.timeline.tracks[audio_index].metadata["filmtool"]
        assert settings["muted"] is True
        assert settings.get("solo", False) is False
    finally:
        root.destroy()


def test_timeline_panel_split_trim_drag_lock_and_reopen(tmp_path):
    from types import SimpleNamespace

    root = tk.Tk()
    root.withdraw()
    try:
        project = Project.create(tmp_path / "timeline-editing-ui", fps=24)
        project.timeline.tracks[0].append(_clip("edit-me", frames=96, fps=24))
        project.save()

        panel = TimelinePanel(root)
        panel.pack(fill="both", expand=True)
        panel.set_project(project)
        root.update_idletasks()
        clip_id = timeline_inventory(project)[0].clip_id
        panel.selected_clip_id = clip_id
        panel.refresh()

        panel.playhead_seconds = 1.0
        panel.split_selected()
        split_items = timeline_inventory(project)
        assert [item.duration_frames for item in split_items] == [24, 72]
        assert panel.session.can_undo
        panel.undo()
        assert [item.duration_frames for item in timeline_inventory(project)] == [96]

        panel.trim_start.set(10)
        panel.trim_end.set(70)
        panel.apply_trim()
        assert timeline_inventory(project)[0].duration_frames == 60
        panel.undo()
        assert timeline_inventory(project)[0].duration_frames == 96

        panel._drag_origin = (clip_id, 122.0, 52.0)
        panel._on_release(SimpleNamespace(x=432, y=52))
        moved = timeline_inventory(project)
        assert len(moved) == 1
        assert moved[0].clip_id == clip_id
        assert moved[0].item_index == 1
        assert panel.session.can_undo

        panel.toggle_lock()
        assert project.timeline.tracks[0].metadata["filmtool"]["locked"] is True
        locked_state = otio.adapters.write_to_string(project.timeline, "otio_json")
        panel.nudge(-1)
        assert "locked" in panel.status.cget("text").lower()
        assert otio.adapters.write_to_string(project.timeline, "otio_json") == locked_state

        panel.undo()
        assert project.timeline.tracks[0].metadata.get("filmtool", {}).get("locked", False) is False
        panel.set_project(None)
        panel.set_project(Project.load(project.root))
        reopened = timeline_inventory(panel.project)
        assert len(reopened) == 1
        assert reopened[0].clip_id == clip_id
        assert reopened[0].item_index == 1
    finally:
        root.destroy()
