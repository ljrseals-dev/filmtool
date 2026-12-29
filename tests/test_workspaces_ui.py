import os
import tkinter as tk

import pytest

from filmtool import Project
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
        app = App(root)
        workspace = app.workspace
        workspace.set_project(project)
        root.update_idletasks()
        assert len(workspace.tabs()) == 5
        assert workspace.preview_panel is not None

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

        workspace.timeline_panel.add_track("video")
        assert len(project.timeline.tracks) == 2
    finally:
        root.destroy()
