"""Pinned adapter for the upstream Neural-LUT trainer (no downloads or implicit installs)."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Sequence

NEURAL_LUT_REPOSITORY = "https://github.com/ljrseals-dev/Neural-LUT"
NEURAL_LUT_COMMIT = "5ee212cde9d906a4ed9571327e890ee240845e20"


@dataclass(frozen=True)
class TrainingPair:
    before: Path
    after: Path
    shot_id: str


@dataclass(frozen=True)
class NeuralLutTrainingResult:
    lut_path: Path
    lut_sha256: str
    source_commit: str
    held_out_error: float
    no_change_error: float
    training_pair_count: int
    held_out_shot: str
    input_sha256: tuple[str, ...]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_cube(path: Path) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    sizes = [line.split() for line in lines if line.strip().upper().startswith("LUT_3D_SIZE")]
    if len(sizes) != 1 or len(sizes[0]) != 2 or sizes[0][1] != "33":
        raise ValueError("upstream Neural-LUT must produce a 33-point LUT_3D_SIZE")
    values = []
    for line in lines:
        parts = line.split()
        if len(parts) == 3:
            try:
                rgb = tuple(float(value) for value in parts)
            except ValueError:
                continue
            if not all(math.isfinite(value) and 0.0 <= value <= 1.0 for value in rgb):
                raise ValueError("LUT contains non-finite or out-of-range values")
            values.append(rgb)
    if len(values) != 33 ** 3:
        raise ValueError(f"LUT must contain {33 ** 3} RGB entries; found {len(values)}")


class NeuralLutAdapter:
    """Run a separately checked-out, caller-pinned Neural-LUT Python script.

    The upstream script holds out only the final lexically sorted pair. This
    adapter therefore requires exactly one explicit held-out pair whose shot
    differs from every training shot, and stages it last. It never downloads
    source, models, or datasets.
    """

    def __init__(self, script: str | Path, *, python: str = sys.executable,
                 source_commit: str = NEURAL_LUT_COMMIT, timeout: float = 1800):
        self.script = Path(script).resolve()
        self.python = str(python)
        self.source_commit = str(source_commit)
        self.timeout = float(timeout)
        if self.source_commit != NEURAL_LUT_COMMIT:
            raise ValueError("Neural-LUT source commit is not the reviewed pin")
        if self.timeout <= 0 or not math.isfinite(self.timeout):
            raise ValueError("timeout must be finite and positive")

    def train(self, pairs: Sequence[TrainingPair], output: str | Path) -> NeuralLutTrainingResult:
        pairs = tuple(pairs)
        if len(pairs) < 3:
            raise ValueError("at least two training pairs and one held-out pair are required")
        if not self.script.is_file():
            raise FileNotFoundError(f"Neural-LUT script not found: {self.script}")
        if any(not isinstance(pair, TrainingPair) or not pair.shot_id.strip() for pair in pairs):
            raise ValueError("every pair must have a non-empty shot_id")
        training, heldout = pairs[:-1], pairs[-1]
        if heldout.shot_id in {pair.shot_id for pair in training}:
            raise ValueError("held-out shot must be distinct from every training shot")
        for pair in pairs:
            if not pair.before.is_file() or not pair.after.is_file():
                raise FileNotFoundError("every before/after training frame must exist")
            if pair.before.suffix.lower() != pair.after.suffix.lower():
                raise ValueError("paired frames must use matching file extensions")
        output = Path(output).resolve()
        if output in {path.resolve() for pair in pairs for path in (pair.before, pair.after)}:
            raise ValueError("LUT output must not overwrite a training source frame")
        output.parent.mkdir(parents=True, exist_ok=True)
        hashes = tuple(_sha256(p) for pair in pairs for p in (pair.before, pair.after))
        with tempfile.TemporaryDirectory(prefix="filmtool-neural-lut-") as work:
            root = Path(work)
            before_dir, after_dir = root / "before", root / "after"
            before_dir.mkdir()
            after_dir.mkdir()
            for index, pair in enumerate(training):
                suffix = pair.before.suffix.lower()
                name = f"{index:06d}{suffix}"
                shutil.copyfile(pair.before, before_dir / name)
                shutil.copyfile(pair.after, after_dir / name)
            suffix = heldout.before.suffix.lower()
            name = f"zzzzzz{suffix}"
            shutil.copyfile(heldout.before, before_dir / name)
            shutil.copyfile(heldout.after, after_dir / name)
            candidate = root / "trained.cube"
            completed = subprocess.run(
                [self.python, str(self.script), "train", str(before_dir), str(after_dir), str(candidate)],
                capture_output=True, text=True, timeout=self.timeout, check=False,
            )
            if completed.returncode:
                raise RuntimeError(f"Neural-LUT training failed ({completed.returncode}): {completed.stderr[-4000:]}")
            match = re.search(
                r"held-out error\s+([0-9.eE+-]+)\s+no-change error\s+([0-9.eE+-]+)",
                completed.stdout,
            )
            if not match:
                raise ValueError("upstream trainer did not report held-out and no-change errors")
            held_error, baseline = map(float, match.groups())
            if not (math.isfinite(held_error) and math.isfinite(baseline) and held_error < baseline):
                raise ValueError("trained LUT rejected: held-out error did not beat no-change baseline")
            if not candidate.is_file() or candidate.stat().st_size == 0:
                raise ValueError("upstream trainer did not produce a LUT")
            _validate_cube(candidate)
            staged = output.with_name(output.name + ".filmtool-staged")
            shutil.copyfile(candidate, staged)
            staged.replace(output)
        return NeuralLutTrainingResult(
            lut_path=output, lut_sha256=_sha256(output), source_commit=self.source_commit,
            held_out_error=held_error, no_change_error=baseline,
            training_pair_count=len(training), held_out_shot=heldout.shot_id,
            input_sha256=hashes,
        )
