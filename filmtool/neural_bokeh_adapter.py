"""Independent frame-sequence adapter for the pinned Neural Bokeh Predictor CLI."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Event
from typing import Sequence

NEURAL_BOKEH_REPOSITORY = "https://github.com/ljrseals-dev/neural-brokeh-predictor"
NEURAL_BOKEH_COMMIT = "6e7ee4b1ac345b6e71028b8607c05b1aee0e9296"


@dataclass(frozen=True)
class BokehSettings:
    f_number: float = 1.4
    focal_mm: float = 85.0
    highlight: float = 2.0
    max_radius: float = 24.0


@dataclass(frozen=True)
class BokehSequenceResult:
    frames: tuple[Path, ...]
    source_commit: str
    cache_key: str
    frame_count: int
    original_frames_preserved: bool = True


class NeuralBokehAdapter:
    """Apply upstream still-image rendering to an ordered PNG frame sequence.

    This wrapper does not claim a native video renderer. Filmtool remains
    responsible for timeline timestamps and audio muxing. Inputs are never
    overwritten; outputs are committed only after every frame succeeds.
    """

    def __init__(self, executable: str | Path, *, source_commit: str = NEURAL_BOKEH_COMMIT,
                 weights: str | Path | None = None, depth_dir: str | Path | None = None,
                 settings: BokehSettings = BokehSettings(), timeout: float = 120):
        if source_commit != NEURAL_BOKEH_COMMIT:
            raise ValueError("Neural Bokeh source commit is not the reviewed pin")
        if (weights is None) == (depth_dir is None):
            raise ValueError("provide exactly one of weights or depth_dir")
        numeric = (settings.f_number, settings.focal_mm, settings.highlight, settings.max_radius)
        if not all(math.isfinite(float(value)) for value in numeric):
            raise ValueError("lens settings must be finite")
        if settings.f_number <= 0 or settings.focal_mm <= 0 or settings.max_radius < 0:
            raise ValueError("invalid lens settings")
        self.executable = str(executable)
        self.source_commit = source_commit
        self.weights = Path(weights).resolve() if weights is not None else None
        self.depth_dir = Path(depth_dir).resolve() if depth_dir is not None else None
        self.settings = settings
        self.timeout = float(timeout)
        self._cache: dict[str, tuple[Path, ...]] = {}
        if self.weights is not None and not self.weights.is_file():
            raise FileNotFoundError(self.weights)
        if self.depth_dir is not None and not self.depth_dir.is_dir():
            raise NotADirectoryError(self.depth_dir)
        if self.timeout <= 0:
            raise ValueError("timeout must be positive")

    def _key(self, frames: tuple[Path, ...]) -> str:
        digest = hashlib.sha256()
        digest.update(self.source_commit.encode())
        digest.update(repr(self.settings).encode())
        digest.update(str(self.weights or self.depth_dir).encode())
        executable_path = Path(self.executable)
        if executable_path.is_file():
            with executable_path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
        if self.weights is not None:
            with self.weights.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
        for frame in frames:
            digest.update(frame.name.encode())
            with frame.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            if self.depth_dir is not None:
                depth = self.depth_dir / (frame.stem + ".pgm")
                if not depth.is_file():
                    raise FileNotFoundError(f"missing depth map for {frame.name}: {depth}")
                digest.update(depth.read_bytes())
        return digest.hexdigest()

    def render_sequence(self, frames: Sequence[str | Path], output_dir: str | Path,
                        *, cancel: Event | None = None) -> BokehSequenceResult:
        source = tuple(Path(frame).resolve() for frame in frames)
        if not source:
            raise ValueError("frame sequence must not be empty")
        if len({str(path) for path in source}) != len(source):
            raise ValueError("frame sequence contains duplicate input paths")
        if any(not path.is_file() or path.suffix.lower() != ".png" for path in source):
            raise ValueError("upstream Neural Bokeh accepts existing PNG frames only")
        output_dir = Path(output_dir).resolve()
        if any(path.parent == output_dir for path in source):
            raise ValueError("output directory must not contain source frames")
        key = self._key(source)
        cached = self._cache.get(key)
        if cached and all(path.is_file() for path in cached):
            return BokehSequenceResult(cached, self.source_commit, key, len(cached))
        output_dir.mkdir(parents=True, exist_ok=True)
        final_paths = tuple(output_dir / f"{index:08d}_{frame.name}" for index, frame in enumerate(source))
        with tempfile.TemporaryDirectory(prefix="filmtool-bokeh-", dir=output_dir) as work:
            root = Path(work)
            staged = []
            track = root / "track.state"
            for index, frame in enumerate(source):
                if cancel is not None and cancel.is_set():
                    raise InterruptedError("bokeh render cancelled; no output frames committed")
                destination = root / f"{index:08d}.png"
                command = [self.executable, "render", str(frame), str(destination)]
                if self.weights is not None:
                    command += ["--weights", str(self.weights)]
                else:
                    command += ["--depth", str(self.depth_dir / (frame.stem + ".pgm"))]
                command += [
                    "--fnum", str(self.settings.f_number),
                    "--focal", str(self.settings.focal_mm),
                    "--highlight", str(self.settings.highlight),
                    "--maxr", str(self.settings.max_radius),
                    "--track", str(track),
                ]
                completed = subprocess.run(command, capture_output=True, text=True,
                                           timeout=self.timeout, check=False)
                if completed.returncode or not destination.is_file() or destination.stat().st_size == 0:
                    raise RuntimeError(
                        f"Neural Bokeh failed on frame {frame.name} ({completed.returncode}): "
                        f"{completed.stderr[-3000:]}"
                    )
                staged.append(destination)
            for candidate, final in zip(staged, final_paths):
                candidate.replace(final)
        self._cache[key] = final_paths
        return BokehSequenceResult(final_paths, self.source_commit, key, len(final_paths))
