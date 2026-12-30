import pytest
from filmtool.media import ingest_media, verify_media, find_missing_media, relink_media
from .conftest import make_video


def test_ingest_checksum_and_relink(project, tmp_path):
    source = make_video(tmp_path / "src.mp4", "red")
    result = ingest_media(project, [source])[0]
    assert result.ok
    original_checksum = project.media[result.data].metadata["sha256"]
    assert len(original_checksum) == 64

    source.unlink()
    assert result.data in find_missing_media(project)
    replacement = make_video(tmp_path / "new.mp4", "blue")

    with pytest.raises(PermissionError):
        relink_media(project, result.data, replacement)

    relink_media(project, result.data, replacement, allow_checksum_mismatch=True)
    entry = project.media[result.data]
    verification = verify_media(project)[0]

    # Explicit approval establishes a new current checksum baseline; provenance
    # retains the prior checksum and the approval decision.
    assert verification["status"] == "checksum_match"
    assert entry.metadata["sha256"] == verification["actual_sha256"]
    assert entry.metadata["previous_sha256"] == original_checksum
    assert entry.metadata["checksum_mismatch_approved"] is True


def test_corrupt_media_rejected(project, tmp_path):
    path = tmp_path / "bad.mp4"
    path.write_bytes(b"not media")
    result = ingest_media(project, [path])[0]
    assert not result.ok
    assert not project.media
