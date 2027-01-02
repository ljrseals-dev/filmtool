from ui.filmtool_ui.scene3d import draw_scene
from filmtool.visual_simulation import build_visual_scene


class RecordingCanvas:
    def __init__(self):
        self.calls = []
    def delete(self, *args): self.calls.append(("delete", args))
    def create_polygon(self, *args, **kwargs): self.calls.append(("polygon", args, kwargs))
    def create_oval(self, *args, **kwargs): self.calls.append(("oval", args, kwargs))
    def create_text(self, *args, **kwargs): self.calls.append(("text", args, kwargs))
    def winfo_width(self): return 800
    def winfo_height(self): return 480


def test_software_3d_preview_draws_shaded_geometry_and_status():
    canvas = RecordingCanvas()
    draw_scene(canvas, build_visual_scene("normal_operation", "three_quarter_product"), 1.25)
    polygons = [call for call in canvas.calls if call[0] == "polygon"]
    assert len(polygons) >= 20
    assert all(call[2].get("fill", "").startswith("#") for call in polygons)
    assert any("SOFTWARE 3D PREVIEW" in str(call) for call in canvas.calls if call[0] == "text")


def test_camera_presets_and_scenarios_render_without_external_dependencies():
    for camera in ("top_down", "cutaway", "exploded", "orbit", "macro", "establishing"):
        canvas = RecordingCanvas()
        draw_scene(canvas, build_visual_scene("sensor_failure", camera), 2.0)
        assert any(call[0] == "polygon" for call in canvas.calls)
        assert any(call[0] == "oval" for call in canvas.calls)
