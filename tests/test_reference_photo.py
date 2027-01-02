from pathlib import Path

import pytest

from filmtool.reference_photo import ReferencePhotoWorkspace, validate_svg


def test_import_preserves_original_and_records_hash(tmp_path):
    source = tmp_path / "camera.png"
    source.write_bytes(b"synthetic-image-bytes")
    project = tmp_path / "project"
    workspace = ReferencePhotoWorkspace(project)
    entry = workspace.import_photo(source)
    stored = project / entry["stored_path"]
    assert stored.read_bytes() == source.read_bytes()
    assert entry["sha256"] == entry["provenance"]["content_sha256"]
    assert workspace.list_references()[0]["id"] == entry["id"]


def test_transform_is_non_destructive_and_bounded(tmp_path):
    source = tmp_path / "ref.jpg"
    source.write_bytes(b"photo")
    workspace = ReferencePhotoWorkspace(tmp_path / "project")
    entry = workspace.import_photo(source)
    workspace.update_transform(entry["id"], x=12, opacity=0.4, scale=1.25)
    assert (workspace.root / entry["stored_path"]).read_bytes() == b"photo"
    assert workspace.list_references()[0]["transform"]["opacity"] == 0.4
    with pytest.raises(ValueError):
        workspace.update_transform(entry["id"], opacity=2)


def test_rejects_unsupported_or_oversized_files(tmp_path):
    workspace = ReferencePhotoWorkspace(tmp_path / "project", max_bytes=4)
    bad = tmp_path / "bad.svg"
    bad.write_bytes(b"<svg/>")
    with pytest.raises(ValueError):
        workspace.import_photo(bad)
    large = tmp_path / "large.png"
    large.write_bytes(b"12345")
    with pytest.raises(ValueError):
        workspace.import_photo(large)


def test_svg_validation_rejects_active_and_external_content():
    validate_svg('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0"/></svg>')
    for source in (
        '<!DOCTYPE svg [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><svg/>',
        '<svg><script>alert(1)</script></svg>',
        '<svg><image href="https://example.com/a.png"/></svg>',
        '<svg onload="alert(1)"/>',
        '<svg><style>@import url(https://evil.example/x.css);</style></svg>',
        '<svg><rect style="fill:url(https://evil.example/x)"/></svg>',
        '<svg><rect style="background:url(data:image/svg+xml,evil)"/></svg>',
    ):
        with pytest.raises(ValueError):
            validate_svg(source)


def test_annotation_is_editable_and_project_relative(tmp_path):
    workspace = ReferencePhotoWorkspace(tmp_path / "project")
    source = tmp_path / "ref.webp"
    source.write_bytes(b"image")
    entry = workspace.import_photo(source)
    output = workspace.create_svg_annotation(
        entry["id"], '<svg xmlns="http://www.w3.org/2000/svg"><circle r="3"/></svg>',
        Path("art/annotation.svg"),
    )
    assert output.read_text(encoding="utf-8").startswith("<svg")
    with pytest.raises(ValueError):
        workspace.create_svg_annotation(entry["id"], "<svg/>", "../escape.svg")


def test_photo_inspection_palette_and_silhouette_trace(tmp_path):
    image_module = pytest.importorskip("PIL.Image")
    image = image_module.new("RGB", (32, 24), "white")
    for y in range(6, 18):
        for x in range(8, 24):
            image.putpixel((x, y), (0, 0, 0))
    source = tmp_path / "shape.png"
    image.save(source)
    workspace = ReferencePhotoWorkspace(tmp_path / "project")
    entry = workspace.import_photo(source)
    info = workspace.inspect_photo(entry["id"])
    assert (info["width"], info["height"], info["format"]) == (32, 24, "PNG")
    palette = workspace.sample_palette(entry["id"], colors=2)
    assert palette and all(item["hex"].startswith("#") for item in palette)
    svg_path = workspace.trace_silhouette(entry["id"], "vectors/silhouette.svg", threshold=128)
    svg = svg_path.read_text(encoding="utf-8")
    assert "<path" in svg and "viewBox=" in svg
    assert source.read_bytes() == (workspace.root / entry["stored_path"]).read_bytes()


def test_trace_rejects_invalid_settings(tmp_path):
    source = tmp_path / "shape.png"
    image_module = pytest.importorskip("PIL.Image")
    image_module.new("RGB", (8, 8), "white").save(source)
    workspace = ReferencePhotoWorkspace(tmp_path / "project")
    entry = workspace.import_photo(source)
    with pytest.raises(ValueError):
        workspace.trace_silhouette(entry["id"], "vectors/no.svg", threshold=300)

def test_transform_rejects_non_finite_and_invalid_crop_values(tmp_path):
    source = tmp_path / "ref.png"
    source.write_bytes(b"image")
    workspace = ReferencePhotoWorkspace(tmp_path / "project")
    entry = workspace.import_photo(source)
    with pytest.raises(ValueError):
        workspace.update_transform(entry["id"], x=float("nan"))
    with pytest.raises(ValueError):
        workspace.update_transform(entry["id"], crop=[0.8, 0.0, 0.4, 1.0])
    with pytest.raises(ValueError):
        workspace.update_transform(entry["id"], crop=[0.0, 0.0, float("inf"), 1.0])


def test_transparent_black_pixels_do_not_become_silhouette(tmp_path):
    image_module = pytest.importorskip("PIL.Image")
    source = tmp_path / "transparent.png"
    image = image_module.new("RGBA", (24, 24), (0, 0, 0, 0))
    image.save(source)
    workspace = ReferencePhotoWorkspace(tmp_path / "project")
    entry = workspace.import_photo(source)
    output = workspace.trace_silhouette(entry["id"], "vectors/empty.svg")
    svg = output.read_text(encoding="utf-8")
    assert 'd=""' in svg


def test_canvas_composites_transformed_reference_without_mutating_source(tmp_path):
    image_module = pytest.importorskip("PIL.Image")
    source = tmp_path / "layer.png"
    image_module.new("RGBA", (8, 8), (240, 20, 10, 255)).save(source)
    project = tmp_path / "project"
    workspace = ReferencePhotoWorkspace(project)
    entry = workspace.import_photo(source)
    workspace.update_transform(entry["id"], x=2, y=1, scale=2, opacity=0.5, crop=[0.5, 0, 0.5, 1])
    original = source.read_bytes()
    output = workspace.render_canvas("previews/board.png", width=32, height=24)
    with image_module.open(output) as rendered:
        assert rendered.mode == "RGBA"
        assert rendered.getpixel((5, 3))[0] > 200
        assert 120 <= rendered.getpixel((5, 3))[3] <= 136
        assert rendered.getpixel((1, 1))[3] == 0
    assert source.read_bytes() == original
    assert (project / entry["stored_path"]).read_bytes() == original
    with pytest.raises(FileExistsError):
        workspace.render_canvas("previews/board.png", width=32, height=24)



def test_perspective_registration_warps_layer_without_mutating_original(tmp_path):
    image_module = pytest.importorskip("PIL.Image")
    source = tmp_path / "perspective.png"
    image_module.new("RGBA", (20, 20), (220, 30, 10, 255)).save(source)
    workspace = ReferencePhotoWorkspace(tmp_path / "project")
    entry = workspace.import_photo(source)
    original = source.read_bytes()
    quad = [[0.1, 0.0], [0.9, 0.1], [1.0, 0.9], [0.0, 1.0]]
    workspace.update_transform(entry["id"], perspective_quad=quad)
    output = workspace.render_canvas("perspective/registered.png", width=32, height=32)
    with image_module.open(output) as rendered:
        assert rendered.size == (32, 32)
        assert rendered.getchannel("A").getbbox() is not None
    assert source.read_bytes() == original
    assert (workspace.root / entry["stored_path"]).read_bytes() == original
    assert workspace.list_references()[0]["transform"]["perspective_quad"] == quad


def test_perspective_registration_rejects_invalid_quadrilaterals(tmp_path):
    source = tmp_path / "perspective.png"
    source.write_bytes(b"image")
    workspace = ReferencePhotoWorkspace(tmp_path / "project")
    entry = workspace.import_photo(source)
    for quad in (
        [[0, 0], [1, 1], [0, 1], [1, 0]],
        [[0, 0], [1, 0], [0.5, 0.2], [0, 1]],
        [[0, 0], [1, 0], [1, 1], [0, float("inf")]],
    ):
        with pytest.raises(ValueError):
            workspace.update_transform(entry["id"], perspective_quad=quad)


def test_canvas_rejects_invalid_dimensions_and_background(tmp_path):
    pytest.importorskip("PIL.Image")
    workspace = ReferencePhotoWorkspace(tmp_path / "project")
    with pytest.raises(ValueError):
        workspace.render_canvas("board.png", width=0, height=20)
    with pytest.raises(ValueError):
        workspace.render_canvas("board.png", width=20, height=20, background=(0, 0, 0, 999))


def test_canvas_clips_layers_at_negative_canvas_coordinates(tmp_path):
    image_module = pytest.importorskip("PIL.Image")
    source = tmp_path / "corner.png"
    image_module.new("RGBA", (4, 4), (0, 200, 0, 255)).save(source)
    workspace = ReferencePhotoWorkspace(tmp_path / "project")
    entry = workspace.import_photo(source)
    workspace.update_transform(entry["id"], x=-2, y=-1)
    output = workspace.render_canvas("corner.png", width=4, height=4)
    with image_module.open(output) as rendered:
        assert rendered.getpixel((0, 0)) == (0, 200, 0, 255)
        assert rendered.getpixel((3, 3))[3] == 0
