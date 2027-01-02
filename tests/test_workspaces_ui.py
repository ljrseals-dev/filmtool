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
        assert len(workspace.tabs()) == 8
        assert any(workspace.tab(tab_id, "text") == "Audio Mixer" for tab_id in workspace.tabs())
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

        timeline_panel = workspace.timeline_panel
        timeline_panel.selected_clip_id = clip_id
        timeline_panel.refresh()
        timeline_panel.toggle_mute()
        assert project.timeline.tracks[0].metadata["filmtool"]["muted"] is True
        timeline_panel.toggle_solo()
        assert project.timeline.tracks[0].metadata["filmtool"]["solo"] is True
    finally:
        root.destroy()



def test_template_discovery_gallery_is_available_and_read_only(tmp_path):
    from filmtool.template_discovery import TemplateRecord

    root = tk.Tk()
    root.withdraw()
    try:
        app = App(root)
        app.open_discovery()
        window = app.discovery_window
        assert window is not None
        window.catalog.add(TemplateRecord(
            id="gallery-noir", title="Illustrative Noir Reference",
            description="A synthetic gallery test record.",
            categories=("film noir",), visual_style=("monochrome",),
            source_name="Test fixture", source_url="https://example.org/noir",
            rights_status="review_required", preview_ref="synthetic:gallery-noir",
        ))
        window._render()
        root.update_idletasks()
        assert window.cards.exists("gallery-noir")
        assert "local catalog only" in window.status.get()
        assert app.project is None
    finally:
        root.destroy()



def test_filmtool_branding_and_dark_theme_are_applied(tmp_path):
    from filmtool_ui.app import FILMTOOL_COLORS
    from tkinter import ttk

    root = tk.Tk()
    root.withdraw()
    try:
        app = App(root)
        root.update_idletasks()
        assert app.brand_header.winfo_exists()
        assert app.brand_wordmark.cget("text") == "FILMTOOL"
        assert app.brand_header.tagline.cget("text") == "LOCAL-FIRST FILMMAKING STUDIO"
        assert root.cget("background") == FILMTOOL_COLORS["background"]
        assert app.style.theme_use() == "clam" if "clam" in app.style.theme_names() else True
        assert isinstance(app.workspace, ttk.Notebook)
        assert len(app.workspace.tabs()) == 8
    finally:
        root.destroy()



def test_visual_simulation_workspace_has_functional_transport_and_scenario_controls():
    from filmtool_ui.visual_simulation import VisualSimulationPanel

    root = tk.Tk()
    root.withdraw()
    try:
        panel = VisualSimulationPanel(root)
        panel.pack()
        root.update_idletasks()
        assert panel.scene["scenario"] == "normal_operation"
        panel.scenario.set("sensor_failure")
        panel._scenario_changed()
        assert panel.scene["scenario"] == "sensor_failure"
        panel.camera.set("top_down")
        panel._camera_changed()
        assert panel.scene["camera"]["name"] == "top_down"
        panel.speed_var.set("2×")
        panel._speed_changed()
        assert panel.speed == 2.0
        panel.toggle_play()
        assert panel.playing is True
        panel.pause()
        assert panel.playing is False
        panel.position = 3.0
        panel.reset()
        assert panel.position == 0.0
        assert panel.play_button.cget("text") == "Play"
        panel.destroy()
    finally:
        root.destroy()
