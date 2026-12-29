"""Tests for Project model."""
from __future__ import annotations

from pathlib import Path

import opentimelineio as otio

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
