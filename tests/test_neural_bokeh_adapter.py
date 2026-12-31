from pathlib import Path
import subprocess
from threading import Event

import pytest

from filmtool.neural_bokeh_adapter import NeuralBokehAdapter


def test_bokeh_sequence_preserves_sources_and_commits_outputs(tmp_path, monkeypatch):
    executable = tmp_path / "nbp"
    executable.write_text("stub")
    weights = tmp_path / "weights.bin"
    weights.write_bytes(b"reviewed test weights")
    frames = []
    for index in range(2):
        frame = tmp_path / f"frame{index}.png"
        frame.write_bytes(b"original" + bytes([index]))
        frames.append(frame)

    def run(args, **kwargs):
        Path(args[3]).write_bytes(b"rendered" + bytes([len(args)]))
        return subprocess.CompletedProcess(args, 0, "wrote frame", "")
    monkeypatch.setattr(subprocess, "run", run)
    adapter = NeuralBokehAdapter(executable, weights=weights)
    result = adapter.render_sequence(frames, tmp_path / "rendered")
    assert result.frame_count == 2
    assert all(path.is_file() for path in result.frames)
    assert frames[0].read_bytes() == b"original\x00"
    assert frames[1].read_bytes() == b"original\x01"
    assert adapter.render_sequence(frames, tmp_path / "rendered").frames == result.frames


def test_bokeh_cancellation_commits_no_outputs(tmp_path, monkeypatch):
    executable = tmp_path / "nbp"
    executable.write_text("stub")
    weights = tmp_path / "weights.bin"
    weights.write_bytes(b"weights")
    frame = tmp_path / "frame.png"
    frame.write_bytes(b"original")
    cancel = Event()
    cancel.set()
    adapter = NeuralBokehAdapter(executable, weights=weights)
    with pytest.raises(InterruptedError):
        adapter.render_sequence([frame], tmp_path / "out", cancel=cancel)
    assert not (tmp_path / "out" / "00000000_frame.png").exists()


def test_bokeh_requires_explicit_model_or_depth(tmp_path):
    executable = tmp_path / "nbp"
    executable.write_text("stub")
    with pytest.raises(ValueError, match="exactly one"):
        NeuralBokehAdapter(executable)
