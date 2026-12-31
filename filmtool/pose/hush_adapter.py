"""Isolated adapter for the optional Hush Kinect Pose TensorRT implementation.

The adapter accepts a depth frame in metres. It does not open cameras, download
models, or claim inference succeeded unless the external worker returns a valid
17-joint result. Hush is executed in a child process to avoid importing its
bare-named modules into Filmtool's Python process.
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..provenance import append_event


HUSH_REPOSITORY = "ljrseals-dev/fuzzy-happiness"
HUSH_PINNED_REVISION = "83e5b476e3893879c515919caea972d6e50c0322"
JOINT_COUNT = 17

_WORKER = r"""
import json
import sys
from pathlib import Path

import numpy as np

repo, engine, input_path, intrinsics_json = sys.argv[1:5]
sys.path.insert(0, str(Path(repo) / "hush_pose"))
from preprocess import preprocess_depth
from trt_runner import TRTRunner
from postprocess import decode_skeleton
from common import Intrinsics

intr = Intrinsics(**json.loads(intrinsics_json))
depth = np.load(input_path, allow_pickle=False)
runner = None
try:
    runner = TRTRunner(engine)
    heatmaps = runner.infer(preprocess_depth(depth))
    result = decode_skeleton(heatmaps, depth, intr)
    print(json.dumps(result, separators=(",", ":"), allow_nan=False))
finally:
    if runner is not None:
        runner.close()
"""


@dataclass(frozen=True)
class PoseIntrinsics:
    fx: float
    fy: float
    cx: float
    cy: float
    width: int
    height: int

    def validate(self) -> None:
        for name in ("fx", "fy", "cx", "cy"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"intrinsics {name} must be a finite number")
        if self.fx <= 0 or self.fy <= 0:
            raise ValueError("intrinsics focal lengths must be positive")
        if (isinstance(self.width, bool) or isinstance(self.height, bool)
                or not isinstance(self.width, int) or not isinstance(self.height, int)
                or self.width <= 0 or self.height <= 0
                or self.width > 8192 or self.height > 8192
                or self.width * self.height > 16_777_216):
            raise ValueError("intrinsics dimensions must be positive integers within the 16-megapixel limit")


class HushPoseAdapter:
    """Run the pinned Hush depth estimator against one explicitly supplied frame."""

    def __init__(
        self,
        repository_path: str | Path,
        engine_path: str | Path,
        *,
        expected_engine_sha256: str,
        expected_revision: str = HUSH_PINNED_REVISION,
        python_executable: str = sys.executable,
        timeout: float = 60.0,
    ) -> None:
        self.repository_path = Path(repository_path).expanduser().resolve()
        self.engine_path = Path(engine_path).expanduser().resolve()
        self.expected_engine_sha256 = expected_engine_sha256.lower()
        self.expected_revision = expected_revision.lower()
        self.python_executable = python_executable
        self.timeout = timeout
        if len(self.expected_revision) != 40 or any(c not in "0123456789abcdef" for c in self.expected_revision):
            raise ValueError("expected_revision must be a full 40-character Git commit SHA")
        if len(self.expected_engine_sha256) != 64 or any(c not in "0123456789abcdef" for c in self.expected_engine_sha256):
            raise ValueError("expected_engine_sha256 must be a 64-character SHA-256 digest")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be finite and positive")

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _verify_installation(self) -> tuple[str, str]:
        if not self.repository_path.is_dir() or not (self.repository_path / "hush_pose").is_dir():
            raise FileNotFoundError("Hush repository path must contain hush_pose/")
        git = shutil.which("git")
        if not git:
            raise FileNotFoundError("git executable is required to verify the Hush source revision")
        result = subprocess.run(
            [git, "-C", str(self.repository_path), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True, timeout=10,
        )
        revision = result.stdout.strip().lower()
        if revision != self.expected_revision:
            raise ValueError(f"Hush source revision mismatch: expected {self.expected_revision}, got {revision}")
        if not self.engine_path.is_file():
            raise FileNotFoundError(self.engine_path)
        engine_hash = self._sha256(self.engine_path)
        if engine_hash != self.expected_engine_sha256:
            raise ValueError("TensorRT engine SHA-256 does not match the approved digest")
        return revision, engine_hash

    def estimate(
        self,
        depth_m: Any,
        intrinsics: PoseIntrinsics,
        *,
        project_root: str | Path | None = None,
        artifact_id: str = "depth-pose-frame",
        frame_index: int | None = None,
        pts: int | None = None,
        time_base: str | None = None,
    ) -> dict[str, Any]:
        """Estimate one 17-joint skeleton from a float depth image in metres."""
        try:
            import numpy as np
        except ImportError as exc:
            raise RuntimeError("Hush adapter requires NumPy; install the optional pose dependencies") from exc
        intrinsics.validate()
        raw_depth = np.asarray(depth_m)
        if raw_depth.ndim != 2 or raw_depth.shape != (intrinsics.height, intrinsics.width):
            raise ValueError("depth frame shape must match intrinsics height and width")
        if raw_depth.size > 16_777_216:
            raise ValueError("depth frame exceeds the 16-megapixel processing limit")
        depth = np.asarray(raw_depth, dtype=np.float32)
        if not np.isfinite(depth).all() or (depth < 0).any():
            raise ValueError("depth frame must contain finite, non-negative metre values")
        revision, engine_hash = self._verify_installation()
        raw = np.ascontiguousarray(depth, dtype=np.float32)
        source_hash = hashlib.sha256(raw.tobytes(order="C")).hexdigest()
        with tempfile.TemporaryDirectory(prefix="filmtool-hush-") as temporary:
            input_path = Path(temporary) / "depth.npy"
            np.save(input_path, raw, allow_pickle=False)
            command = [
                self.python_executable, "-I", "-c", _WORKER,
                str(self.repository_path), str(self.engine_path), str(input_path),
                json.dumps(asdict(intrinsics), separators=(",", ":"), allow_nan=False),
            ]
            result = subprocess.run(
                command, capture_output=True, text=True, check=True, timeout=self.timeout,
                cwd=str(self.repository_path),
            )
        try:
            skeleton = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise ValueError("Hush worker returned invalid JSON") from exc
        joints = skeleton.get("joints") if isinstance(skeleton, dict) else None
        if not isinstance(joints, list) or len(joints) != JOINT_COUNT:
            raise ValueError("Hush worker returned an invalid skeleton; expected 17 joints")
        for index, joint in enumerate(joints):
            if not isinstance(joint, dict) or not isinstance(joint.get("name"), str):
                raise ValueError(f"Hush joint {index} is malformed")
            confidence = joint.get("conf")
            if not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
                raise ValueError(f"Hush joint {index} has invalid confidence")
            xyz = joint.get("xyz")
            if xyz is not None and (
                not isinstance(xyz, list) or len(xyz) != 3
                or any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in xyz)
            ):
                raise ValueError(f"Hush joint {index} has invalid camera-space coordinates")
        skeleton["source"] = {
            "repository": HUSH_REPOSITORY,
            "revision": revision,
            "engine_sha256": engine_hash,
            "input_depth_sha256": source_hash,
            "units": "metres",
            "coordinate_frame": "camera",
            "single_person_model": True,
            "frame_index": frame_index,
            "pts": pts,
            "time_base": time_base,
        }
        if project_root is not None:
            canonical = json.dumps(skeleton, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
            event = append_event(
                project_root, "pose.hush_inference", artifact_id=artifact_id,
                source_sha256=source_hash, output_sha256=hashlib.sha256(canonical).hexdigest(),
                details=skeleton["source"],
            )
            skeleton["provenance_event_hash"] = event["event_hash"]
        return skeleton
