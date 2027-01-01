import shutil
import subprocess
import hashlib

import pytest

from filmtool.media import find_missing_media, generate_thumbnail, ingest_media, list_media, relink_media, verify_media
from filmtool.project import Project

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not installed",
)


def make_video(path, color='red'):
    subprocess.run([
        "ffmpeg", "-hide_banner", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"color=c={color}:s=64x36:r=10:d=1",
        "-f", "lavfi", "-i", "sine=duration=1",
        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
    ], check=True)
    return path


def test_ingest_video_and_document_with_provenance(tmp_path):
    project = Project.create(tmp_path / "project")
    video = make_video(tmp_path / "scene.mp4")
    document = tmp_path / "script.fountain"
    document.write_text("INT. ROOM - DAY\n\nA scene.", encoding="utf-8")
    source_hash = hashlib.sha256(video.read_bytes()).hexdigest()
    results = ingest_media(project, [video, document])
    assert [result.ok for result in results] == [True, True]
    assert project.media["scene"].kind == "video"
    assert project.media["scene"].metadata["sha256"] == source_hash
    assert project.media["script"].kind == "document"
    assert list_media(project, kind="document")[0].id == "script"
    assert verify_media(project)[0]["status"] == "checksum_match"


def test_duplicate_ingest_and_missing_media_detection(tmp_path):
    project = Project.create(tmp_path / "project")
    video = make_video(tmp_path / "scene.mp4")
    first = ingest_media(project, [video])[0]
    second = ingest_media(project, [video])[0]
    assert first.ok
    assert second.status.value == "skipped"
    video.unlink()
    assert find_missing_media(project) == [first.data]


def test_relink_requires_checksum_match_or_explicit_override(tmp_path):
    project = Project.create(tmp_path / "project")
    original = make_video(tmp_path / "original.mp4")
    replacement = make_video(tmp_path / "replacement.mp4", color="blue")
    ingest_media(project, [original])
    original.unlink()
    with pytest.raises(PermissionError, match="checksum differs"):
        relink_media(project, "original", replacement)
    relink_media(project, "original", replacement, allow_checksum_mismatch=True)
    assert project.media["original"].path == str(replacement.resolve())
    assert project.media["original"].proxy_path is None
    assert verify_media(project)[0]["status"] == "checksum_match"


def test_thumbnail_is_generated_without_changing_source(tmp_path):
    project = Project.create(tmp_path / "project")
    video = make_video(tmp_path / "scene.mp4")
    before = video.read_bytes()
    ingest_media(project, [video])
    result = generate_thumbnail(project, "scene")
    assert result.ok, result.error
    assert result.data.is_file()
    assert video.read_bytes() == before


def test_image_ingestion_and_timeline_placement(tmp_path):
    project = Project.create(tmp_path / "project", fps=24)
    image = tmp_path / "still.png"
    subprocess.run([
        "ffmpeg", "-hide_banner", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=c=green:s=64x36",
        "-frames:v", "1", str(image),
    ], check=True)
    imported = ingest_media(project, [image])[0]
    assert imported.ok
    assert project.media["still"].kind == "image"
    placed = project.add_clip(image)
    assert placed.ok
    assert placed.metadata["media_kind"] == "image"
    clip = project.timeline.tracks[0][0]
    assert clip.source_range.duration.to_seconds() == 5.0


@pytest.mark.parametrize("duration", ["NaN", "inf", "-inf", "-0.25", "not-a-duration", True, 10**400])
def test_ingest_rejects_invalid_ffprobe_duration(tmp_path, monkeypatch, duration):
    import filmtool.media as media_module

    project = Project.create(tmp_path / "project")
    source = tmp_path / "broken.mp4"
    source.write_bytes(b"fixture")
    monkeypatch.setattr(media_module, "_probe", lambda _path: {
        "streams": [{"codec_type": "video", "width": 64, "height": 36}],
        "format": {"duration": duration},
    })

    result = ingest_media(project, [source])[0]

    assert not result.ok
    assert "invalid duration" in result.error
    assert "broken" not in project.media


@pytest.mark.parametrize("duration, expected", [(None, None), ("N/A", None), ("", None), ("0", 0.0), ("1.25", 1.25)])
def test_ingest_normalizes_valid_or_unknown_ffprobe_duration(tmp_path, monkeypatch, duration, expected):
    import filmtool.media as media_module

    project = Project.create(tmp_path / "project")
    source = tmp_path / "scene.mp4"
    source.write_bytes(b"fixture")
    monkeypatch.setattr(media_module, "_probe", lambda _path: {
        "streams": [{"codec_type": "video", "width": 64, "height": 36}],
        "format": {"duration": duration},
    })

    result = ingest_media(project, [source])[0]

    assert result.ok, result.error
    assert project.media["scene"].duration_seconds == expected


@pytest.mark.parametrize("payload", ['[]', '{"streams": null}', '{"streams": {}}'])
def test_probe_rejects_invalid_json_structure(tmp_path, monkeypatch, payload):
    from types import SimpleNamespace
    import filmtool.media as media_module

    monkeypatch.setattr(media_module.subprocess, "run", lambda *_args, **_kwargs: SimpleNamespace(stdout=payload))
    with pytest.raises(ValueError, match="invalid media metadata structure"):
        media_module._probe(tmp_path / "fixture.mp4")


@pytest.mark.parametrize("format_metadata", [None, [], "invalid"])
def test_ingest_rejects_invalid_format_metadata_without_registering(tmp_path, monkeypatch, format_metadata):
    import filmtool.media as media_module

    project = Project.create(tmp_path / "project")
    source = tmp_path / "bad-format.mp4"
    source.write_bytes(b"fixture")
    monkeypatch.setattr(media_module, "_probe", lambda _path: {
        "streams": [{"codec_type": "video", "width": 64, "height": 36}],
        "format": format_metadata,
    })

    result = ingest_media(project, [source])[0]

    assert not result.ok
    assert "invalid format metadata" in result.error
    assert "bad-format" not in project.media
