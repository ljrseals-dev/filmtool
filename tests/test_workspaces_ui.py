import os
import tkinter as tk

import pytest
import opentimelineio as otio

from filmtool import Project
from filmtool.editor import timeline_inventory
from filmtool.effects import evaluate_effects
from filmtool.mixing import get_chain
from filmtool.story import load_story
from filmtool.subtitles import parse_srt, save_subtitle_track
from filmtool_ui.app import App


pytestmark = pytest.mark.skipif(
    not os.environ.get("DISPLAY"),
    reason="Tk desktop smoke test requires a display server (Xvfb in CI)",
)


def test_production_workspace_tabs_and_project_workflows(tmp_path):
    root = tk.Tk()
    root.withdraw()
    try:
        project = Project.create(tmp_path / "workspace-project")
        clip = otio.schema.Clip(
            name="Inspector scene",
            media_reference=otio.schema.ExternalReference(target_url=str(tmp_path / "source.mp4")),
            source_range=otio.opentime.TimeRange(
                otio.opentime.RationalTime(0, 24),
                otio.opentime.RationalTime(48, 24),
            ),
        )
        project.timeline.tracks[0].append(clip)
        project.save()
        app = App(root)
        workspace = app.workspace
        workspace.set_project(project)
        root.update_idletasks()
        assert len(workspace.tabs()) == 6
        assert workspace.preview_panel is not None
        preview = workspace.preview_panel
        preview.preview_frame = lambda: None
        preview.timeline_panel.playhead_seconds = 0.0
        preview.step_frame(1)
        assert preview.timeline_panel.playhead_seconds == pytest.approx(1 / project.fps)
        preview.step_frame(-1)
        assert preview.timeline_panel.playhead_seconds == pytest.approx(0.0)
        preview.timeline_panel.playhead_seconds = 100.0
        preview.step_frame(1)
        last_frame = max(0, round(
            timeline_inventory(project)[0].duration_frames
            * project.fps / 24
        ) - 1)
        assert preview.timeline_panel.playhead_seconds == pytest.approx(last_frame / project.fps)

        script = workspace.script_panel
        script.editor.insert(
            "1.0",
            "Title: Workspace Test\nAuthor: QA\n\nINT. ROOM - DAY\n\nA light turns on.\n",
        )
        script.save()
        story = load_story(project)
        assert len(story.scenes) == 1
        assert story.title == "Workspace Test"

        storyboard = workspace.storyboard_panel
        scene = story.scenes[0]
        storyboard.scenes.selection_set(scene.id)
        storyboard.description.set("Wide establishing shot")
        storyboard.add_shot()
        assert len(load_story(project).shots) == 1

        subtitle_panel = workspace.subtitle_panel
        subtitle_panel.track = parse_srt(
            "1\n00:00:00,000 --> 00:00:01,000\nHello\n", language="en"
        )
        save_subtitle_track(project, subtitle_panel.track)
        subtitle_panel.refresh()
        assert subtitle_panel.track.language == "en"

        clip_id = timeline_inventory(project)[0].clip_id
        inspector = workspace.inspector_panel
        inspector.set_selection(clip_id)
        inspector.values["brightness"].set(0.2)
        inspector.values["contrast"].set(1.2)
        inspector.values["volume"].set(0.8)
        inspector.values["fade_in"].set(0.25)
        inspector.apply_video()
        inspector.apply_audio()
        loaded = Project.load(project.root)
        restored = loaded.timeline.tracks[0][0]
        assert evaluate_effects(restored, 1.0)["brightness"] == pytest.approx(0.2)
        assert get_chain(restored) is not None

        workspace.timeline_panel.add_track("video")
        assert len(project.timeline.tracks) == 2
    finally:
        root.destroy()
