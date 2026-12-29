"""Tests for resumable render part keys and manager scaffolding."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from filmtool.render_manager import RenderManager
from filmtool.timeline import ScriptLine, build_timeline_from_script, timeline_hash


def test_part_key_deterministic():
    mgr = RenderManager(MagicMock(), Path("/tmp/filmtool-test-cache"))
    k1 = mgr._part_key("abcd", 30.0, 1920, 1080, 0, 300, "ffmpeg")
    k2 = mgr._part_key("abcd", 30.0, 1920, 1080, 0, 300, "ffmpeg")
    assert k1 == k2
    assert len(k1) == 24


def test_part_key_changes_with_range():
    mgr = RenderManager(MagicMock(), Path("/tmp/filmtool-test-cache"))
    k1 = mgr._part_key("abcd", 30.0, 1920, 1080, 0, 300, "ffmpeg")
    k2 = mgr._part_key("abcd", 30.0, 1920, 1080, 300, 600, "ffmpeg")
    assert k1 != k2


def test_part_key_changes_with_timeline_hash():
    mgr = RenderManager(MagicMock(), Path("/tmp/filmtool-test-cache"))
    k1 = mgr._part_key("aaaa", 30.0, 1920, 1080, 0, 300, "ffmpeg")
    k2 = mgr._part_key("bbbb", 30.0, 1920, 1080, 0, 300, "ffmpeg")
    assert k1 != k2


def test_timeline_hash_used_in_manager(tmp_path: Path):
    lines = [ScriptLine("a", "A", "Hi", measured_duration=1.0)]
    tl = build_timeline_from_script(lines, fps=30.0)
    h = timeline_hash(tl)
    assert isinstance(h, str) and len(h) == 16

    # Mock renderer that just writes an empty file
    renderer = MagicMock()
    renderer.capabilities.return_value = MagicMock(backend="ffmpeg")

    def fake_render_part(timeline, output_path, *args, **kwargs):
        Path(output_path).write_bytes(b"\x00" * 64)
        return Path(output_path)

    renderer.render_part.side_effect = fake_render_part

    mgr = RenderManager(renderer, tmp_path / "cache")
    out = tmp_path / "out.mp4"
    # Will fall back to a short placeholder duration because OTIO duration
    # of a 1-second clip is small; still exercises the path.
    result = mgr.render_resumable(tl, out, fps=30.0, width=320, height=240, chunk_frames=30)
    assert result == out
    assert out.exists()
