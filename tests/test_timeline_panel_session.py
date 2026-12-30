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
