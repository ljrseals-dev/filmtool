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


def test_media_explorer_type_filter_and_asset_inspector(tmp_path):
    from types import SimpleNamespace
    from filmtool_ui.workspaces import MediaPanel

    root = tk.Tk()
    root.withdraw()
    try:
        project = Project.create(tmp_path / "media-explorer")
        source = tmp_path / "still.png"
        source.write_bytes(b"fixture")
        project.register_media(
            "still", source, kind="image", sha256="a" * 64,
            size_bytes=7, mime_type="image/png", width=320, height=200,
        )
        panel = MediaPanel(root)
        panel.set_project(project)
        assert panel.tree.exists("still")
        assert panel.tree.item("still", "values")[2] == "7 B"
        panel.tree.selection_set("still")
        panel.show_selected()
        details = panel.details.get("1.0", "end")
        assert "still" in details
        assert "320 × 200" in details
        assert "byte identity only" in details

        project.register_media(
            "brief", tmp_path / "notes.txt", kind="document",
            sha256="b" * 64, size_bytes=12, mime_type="text/plain",
        )
        panel.kind_filter.set("document")
        panel.refresh()
        assert panel.tree.get_children() == ("brief",)
        panel.kind_filter.set("all")
        panel.query.set("still")
        panel.refresh()
        assert panel.tree.get_children() == ("still",)
    finally:
        root.destroy()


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
        assert any(workspace.tab(tab_id, "text") == "Reference Photos" for tab_id in workspace.tabs())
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


def test_media_explorer_grid_view_selects_asset_and_returns_to_list(tmp_path):
    from filmtool_ui.workspaces import MediaPanel

    root = tk.Tk()
    root.withdraw()
    try:
        project = Project.create(tmp_path / "media-grid")
        image_source = tmp_path / "grid-still.png"
        image_source.write_bytes(b"fixture")
        project.register_media(
            "grid-still", image_source, kind="image",
            sha256="c" * 64, size_bytes=7, mime_type="image/png",
        )
        project.register_media(
            "grid-notes", tmp_path / "grid-notes.txt", kind="document",
            sha256="d" * 64, size_bytes=12, mime_type="text/plain",
        )
        panel = MediaPanel(root)
        panel.set_project(project)
        assert set(panel.grid_tiles) == {"grid-still", "grid-notes"}

        panel.toggle_view()
        assert panel.view_mode.get() == "grid"
        panel.grid_tiles["grid-still"].invoke()
        assert panel.tree.selection() == ("grid-still",)
        assert "grid-still" in panel.details.get("1.0", "end")

        panel.toggle_view()
        assert panel.view_mode.get() == "list"
        assert panel.tree.winfo_manager() == "pack"
    finally:
        root.destroy()


def test_media_explorer_thumbnail_preview_fallbacks(tmp_path):
    from filmtool_ui.workspaces import MediaPanel

    root = tk.Tk()
    root.withdraw()
    try:
        project = Project.create(tmp_path / "thumbnail-inspector")
        panel = MediaPanel(root)
        panel.set_project(project)
        panel._show_thumbnail({})
        assert panel.preview.cget("text") == "No preview generated"

        panel._show_thumbnail({"thumbnail_path": ".filmtool/thumbnails/not-created.jpg"})
        assert panel.preview.cget("text") == "Preview file missing"

        panel._show_thumbnail({"thumbnail_path": "../outside.jpg"})
        assert panel.preview.cget("text") == "Preview file missing"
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


def test_reference_photo_alignment_guides_snap_to_peer_layer_edges():
    from types import SimpleNamespace
    from filmtool_ui.reference_photos import ReferencePhotoPanel

    panel = object.__new__(ReferencePhotoPanel)
    panel.workspace = SimpleNamespace(
        list_references=lambda: [
            {"id": "selected", "transform": {"x": 0, "y": 0, "scale": 1}},
            {"id": "peer", "transform": {"x": 200, "y": 100, "scale": 1}},
        ],
        inspect_photo=lambda reference_id: {"width": 100, "height": 50},
    )
    panel._preview_scale = 0.5
    panel._canvas_origin = (10, 20)
    panel._alignment_guides = (None, None)

    x, y = panel._aligned_position("selected", 93, 49)

    assert x == pytest.approx(100)
    assert y == pytest.approx(50)
    assert panel._alignment_guides == pytest.approx((110, 70))


def test_reference_photo_panel_transform_undo_redo_and_grid_snap(tmp_path):
    from types import SimpleNamespace
    from filmtool_ui.reference_photos import ReferencePhotoPanel

    root = tk.Tk()
    root.withdraw()
    try:
        project = Project.create(tmp_path / "reference-photo-ui")
        panel = ReferencePhotoPanel(root)
        panel.pack(fill="both", expand=True)
        panel.set_project(project)
        source = tmp_path / "synthetic.png"
        source.write_bytes(b"synthetic-image-bytes")
        entry = panel.workspace.import_photo(source)
        panel.refresh()

        panel._update_transform(entry["id"], x=27, y=13)
        assert panel.workspace.list_references()[0]["transform"]["x"] == 27
        panel.undo_transform()
        restored = panel.workspace.list_references()[0]["transform"]
        assert restored["x"] == 0
        assert restored["y"] == 0
        panel.redo_transform()
        assert panel.workspace.list_references()[0]["transform"]["x"] == 27

        panel._crop_vars["x"].set("0.1")
        panel._crop_vars["y"].set("0.2")
        panel._crop_vars["width"].set("0.7")
        panel._crop_vars["height"].set("0.6")
        panel.apply_crop()
        assert panel.workspace.list_references()[0]["transform"]["crop"] == [0.1, 0.2, 0.7, 0.6]
        panel.undo_transform()
        assert panel.workspace.list_references()[0]["transform"]["crop"] is None
        panel.redo_transform()
        assert panel.workspace.list_references()[0]["transform"]["crop"] == [0.1, 0.2, 0.7, 0.6]

        panel.snap_to_grid.set(True)
        panel._drag = (entry["id"], 0, 0, 27, 13)
        panel._drag_motion(SimpleNamespace(x=6, y=8))
        assert panel._vars["x"].get() == "30.00"
        assert panel._vars["y"].get() == "20.00"
        panel._drag_end(SimpleNamespace(x=6, y=8))
        assert panel.workspace.list_references()[0]["transform"]["x"] == 30

        panel.snap_to_grid.set(False)
        panel._selection_bounds = lambda: (10, 10, 110, 60, {"width": 100, "height": 50})
        panel._vars["x"].set("0")
        panel._vars["y"].set("0")
        panel._vars["scale"].set("1")
        panel._drag_start(SimpleNamespace(x=110, y=60))
        assert panel._resize_drag is not None
        panel._drag_motion(SimpleNamespace(x=160, y=85))
        assert float(panel._vars["scale"].get()) == pytest.approx(1.5)
        panel._drag_end(SimpleNamespace(x=160, y=85))
        assert panel.workspace.list_references()[0]["transform"]["scale"] == pytest.approx(1.5)

        # Crop mode exposes a draggable trailing crop corner. The synthetic
        # fixture is not a decodable image, so dimensions are supplied here.
        panel.workspace.inspect_photo = lambda _reference_id: {
            "width": 100, "height": 50
        }
        panel._selection_bounds = lambda: (10, 10, 160, 85, {
            "width": 100, "height": 50
        })
        panel.edit_crop.set(True)
        panel._load_selected()
        crop_rect = panel._crop_rectangle()
        panel._drag_start(SimpleNamespace(x=crop_rect[2], y=crop_rect[3]))
        assert panel._crop_drag is not None
        panel._drag_motion(SimpleNamespace(x=crop_rect[2] + 15, y=crop_rect[3] + 7.5))
        panel._drag_end(SimpleNamespace(x=crop_rect[2] + 15, y=crop_rect[3] + 7.5))
        cropped = panel.workspace.list_references()[0]["transform"]["crop"]
        assert cropped[2] == pytest.approx(0.8)
        assert cropped[3] == pytest.approx(0.7)
        panel.undo_transform()
        assert panel.workspace.list_references()[0]["transform"]["crop"] == [0.1, 0.2, 0.7, 0.6]
        panel.redo_transform()
        assert panel.workspace.list_references()[0]["transform"]["crop"] == pytest.approx(cropped)

        quad = [[0.1, 0.0], [0.9, 0.1], [1.0, 0.9], [0.0, 1.0]]
        for point, pair in enumerate(quad):
            for axis, value in zip(("x", "y"), pair):
                panel._perspective_vars[f"p{point}{axis}"].set(str(value))
        panel.apply_perspective()
        assert panel.workspace.list_references()[0]["transform"]["perspective_quad"] == quad
        panel.undo_transform()
        assert panel.workspace.list_references()[0]["transform"]["perspective_quad"] is None
        panel.redo_transform()
        assert panel.workspace.list_references()[0]["transform"]["perspective_quad"] == quad

        # Interactive P1 drag maps canvas coordinates to normalized destination
        # coordinates and persists a reversible metadata edit.
        panel.reset_crop()
        panel.edit_crop.set(False)
        panel._selection_bounds = lambda: (10, 10, 160, 85, {
            "width": 100, "height": 50
        })
        panel._drag_start(SimpleNamespace(x=25, y=10))
        assert panel._perspective_drag is not None
        panel._drag_motion(SimpleNamespace(x=40, y=17.5))
        panel._drag_end(SimpleNamespace(x=40, y=17.5))
        moved_quad = panel.workspace.list_references()[0]["transform"]["perspective_quad"]
        assert moved_quad[0] == pytest.approx([0.2, 0.1])
        panel.undo_transform()
        assert panel.workspace.list_references()[0]["transform"]["perspective_quad"] == quad
        panel.redo_transform()
        assert panel.workspace.list_references()[0]["transform"]["perspective_quad"] == moved_quad
    finally:
        root.destroy()

