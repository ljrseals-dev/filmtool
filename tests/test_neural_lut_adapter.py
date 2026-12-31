from pathlib import Path
import subprocess

import pytest

from filmtool.neural_lut_adapter import NeuralLutAdapter, TrainingPair


def _cube(path: Path):
    path.write_text("LUT_3D_SIZE 33\n" + "0 0 0\n" * (33 ** 3), encoding="utf-8")


def test_neural_lut_requires_shot_separated_holdout(tmp_path):
    script = tmp_path / "neural_lut.py"
    script.write_text("# pinned upstream script")
    pairs = []
    for index, shot in enumerate(("A", "B", "C")):
        before, after = tmp_path / f"b{index}.png", tmp_path / f"a{index}.png"
        before.write_bytes(b"before" + bytes([index]))
        after.write_bytes(b"after" + bytes([index]))
        pairs.append(TrainingPair(before, after, shot))
    adapter = NeuralLutAdapter(script)
    with pytest.raises(ValueError, match="held-out shot"):
        adapter.train([pairs[0], pairs[1], TrainingPair(pairs[2].before, pairs[2].after, "A")], tmp_path / "out.cube")


def test_neural_lut_trains_and_rejects_non_improving_baseline(tmp_path, monkeypatch):
    script = tmp_path / "neural_lut.py"
    script.write_text("# pinned upstream script")
    pairs = []
    for index, shot in enumerate(("A", "B", "C")):
        before, after = tmp_path / f"b{index}.png", tmp_path / f"a{index}.png"
        before.write_bytes(b"before" + bytes([index]))
        after.write_bytes(b"after" + bytes([index]))
        pairs.append(TrainingPair(before, after, shot))

    def run(args, **kwargs):
        _cube(Path(args[-1]))
        return subprocess.CompletedProcess(args, 0, "held-out error 0.0100   no-change error 0.0200", "")
    monkeypatch.setattr(subprocess, "run", run)
    result = NeuralLutAdapter(script).train(pairs, tmp_path / "out.cube")
    assert result.held_out_error < result.no_change_error
    assert result.training_pair_count == 2
    assert result.held_out_shot == "C"
    assert len(result.lut_sha256) == 64
    assert result.lut_path.is_file()

    def bad_run(args, **kwargs):
        _cube(Path(args[-1]))
        return subprocess.CompletedProcess(args, 0, "held-out error 0.0300   no-change error 0.0200", "")
    monkeypatch.setattr(subprocess, "run", bad_run)
    with pytest.raises(ValueError, match="did not beat"):
        NeuralLutAdapter(script).train(pairs, tmp_path / "rejected.cube")
