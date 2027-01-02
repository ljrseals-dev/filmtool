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
