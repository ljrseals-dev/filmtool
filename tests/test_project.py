"""Tests for Project model."""
from __future__ import annotations

from pathlib import Path

import opentimelineio as otio
import json
import pytest

from filmtool.project import Project, MediaEntry


def test_project_create_and_load(tmp_path: Path):
    root = tmp_path / "myfilm"
    proj = Project.create(root, name="My Film", fps=24.0, width=1280, height=720)
    assert root.exists()
    assert (root / "project.json").exists()
    assert (root / "timeline.otio").exists()
    assert (root / "media").is_dir()
    assert (root / "proxies").is_dir()
    assert proj.fps == 24.0
    assert proj.width == 1280

    loaded = Project.load(root)
    assert loaded.name == "My Film"
    assert loaded.fps == 24.0
    assert loaded.timeline is not None
    assert len(list(loaded.timeline.tracks)) >= 1


def test_register_media(tmp_path: Path):
    proj = Project.create(tmp_path / "p")
    # Create a dummy media file inside project
    media_file = proj.root / "media" / "clip1.mp4"
    media_file.write_bytes(b"fake")
    entry = proj.register_media("clip1", media_file, kind="video")
    assert entry.id == "clip1"
    assert proj.media_abspath("clip1") == media_file.resolve()
    proj.save()
    loaded = Project.load(proj.root)
    assert "clip1" in loaded.media


def test_status(tmp_path: Path):
    proj = Project.create(tmp_path / "p", name="StatusTest")
    st = proj.status()
    assert st["name"] == "StatusTest"
    assert st["clips"] == 0
    assert "timeline_hash" in st


def test_project_load_recovers_an_interrupted_two_file_save(tmp_path: Path):
    root = tmp_path / "recoverable"
    project = Project.create(root, name="Initial")
    old_project = (root / "project.json").read_bytes()

    project.name = "Committed generation"
    project.timeline.name = "Committed timeline"
    project.save()
    # Simulate a crash after one canonical file replacement.
    (root / "project.json").write_bytes(old_project)

    loaded = Project.load(root)
    assert loaded.name == "Committed generation"
    assert loaded.timeline.name == "Committed timeline"
    assert loaded.recovery_performed is True
    assert loaded.status()["recovered_from_interrupted_save"] is True


def test_legacy_project_without_save_manifest_still_loads(tmp_path: Path):
    root = tmp_path / "legacy"
    Project.create(root, name="Legacy")
    (root / ".filmtool" / "save_state.json").unlink()

    loaded = Project.load(root)
    assert loaded.name == "Legacy"
    assert loaded.timeline is not None
    assert loaded.recovery_performed is False


def test_project_recovery_fails_closed_on_corrupt_snapshot(tmp_path: Path):
    root = tmp_path / "damaged"
    project = Project.create(root, name="Safe")
    state = json.loads((root / ".filmtool" / "save_state.json").read_text())
    snapshot = root / state["snapshot_dir"] / "timeline.otio"
    snapshot.write_text("corrupt", encoding="utf-8")
    (root / "timeline.otio").write_text("partial", encoding="utf-8")

    with pytest.raises(RuntimeError, match="checksum mismatch"):
        Project.load(root)
