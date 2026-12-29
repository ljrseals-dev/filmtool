"""Adding media, offline captions, and no UI code in the core."""
import shutil
import sys
import types
from pathlib import Path

import pytest

from filmtool.captions import WhisperCaptioner
from filmtool.project import Project
from filmtool.stage import StageStatus

from .test_flattener import FPS, make


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_add_clip(tmp_path):
    project = Project.create(tmp_path / "p", fps=FPS)
    red = make(tmp_path / "red.mp4", "red")
    assert project.add_clip(red).ok
    assert project.add_clip(red).ok
    assert project.status()["clips"] == 2 and len(project.media) == 1
    assert not project.add_clip(tmp_path / "missing.mp4").ok


def test_whisper_stays_offline_by_default(monkeypatch):
    seen = {}

    class Model:
        def __init__(self, *args, **kwargs):
            seen.update(kwargs)
            raise OSError("not cached")

    monkeypatch.setitem(sys.modules, "faster_whisper",
                        types.SimpleNamespace(WhisperModel=Model))
    result = WhisperCaptioner().transcribe(Path("a.wav"))
    assert seen["local_files_only"] is True
    assert result.status == StageStatus.SKIPPED


def test_core_has_no_ui_imports():
    core = Path(__file__).parents[1] / "filmtool"
    assert not any("tkinter" in p.read_text() for p in core.glob("*.py"))
