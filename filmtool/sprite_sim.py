"""Deterministic offline sprite-generation simulation.

Produces synthetic 17-joint running poses, a timestamped sprite atlas, a
procedural depth preview, and measured CPU-run telemetry. This is a simulator,
not a camera driver, trained pose estimator, diffusion model, or GPU benchmark.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from .sprite_sheet import render_pose_sprite_sheet

_BONES = [
    [0, 1], [0, 2], [1, 3], [2, 4],
    [5, 6], [5, 7], [7, 9], [6, 8], [8, 10],
    [5, 11], [6, 12], [11, 12],
    [11, 13], [13, 15], [12, 14], [14, 16],
]
_NAMES = [
    "nose", "left_eye", "right_eye", "left_ear", "right_ear",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_hip", "right_hip",
    "left_knee", "right_knee", "left_ankle", "right_ankle",
]


def _atomic_write(path: Path, data: bytes, *, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(path)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists() and not overwrite:
            raise FileExistsError(path)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _pose(phase: float, frame_index: int, fps: int) -> dict[str, Any]:
    stride = math.sin(phase)
    lift = max(0.0, math.cos(phase))
    arm = math.sin(phase + math.pi)
    # Camera-space metres; z is depth, y is vertical in the source convention.
    xyz = [
        (0.00, 1.72, 2.40), (-0.035, 1.75, 2.40), (0.035, 1.75, 2.40),
        (-0.07, 1.72, 2.40), (0.07, 1.72, 2.40),
        (-0.22, 1.43, 2.40), (0.22, 1.43, 2.40),
        (-0.36 - 0.12 * arm, 1.20 + 0.08 * lift, 2.40),
        (0.36 + 0.12 * arm, 1.20 - 0.08 * lift, 2.40),
        (-0.42 - 0.22 * arm, 1.02 + 0.12 * lift, 2.40),
        (0.42 + 0.22 * arm, 1.02 - 0.12 * lift, 2.40),
        (-0.14, 0.93, 2.40), (0.14, 0.93, 2.40),
        (-0.17 - 0.16 * stride, 0.53 + 0.05 * lift, 2.40),
        (0.17 + 0.16 * stride, 0.53 - 0.05 * lift, 2.40),
        (-0.18 - 0.34 * stride, 0.12 + 0.12 * lift, 2.40),
        (0.18 + 0.34 * stride, 0.12 - 0.12 * lift, 2.40),
    ]
    joints = [
        {"name": name, "xyz": [round(v, 6) for v in point], "conf": 0.98}
        for name, point in zip(_NAMES, xyz)
    ]
    return {
        "joints": joints,
        "bones": _BONES,
        "source": {
            "frame_index": frame_index,
            "pts": frame_index,
            "time_base": f"1/{fps}",
            "coordinate_frame": "camera",
            "units": "metres",
            "source_kind": "synthetic_simulation",
        },
    }


def _depth_preview(frames: list[dict[str, Any]], path: Path, *, overwrite: bool) -> str:
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError("depth preview requires Pillow; install filmtool[sprite]") from exc
    width, height = 640, 480
    image = Image.new("RGB", (width, height), (18, 12, 48))
    pixels = image.load()
    # A deterministic purple-to-cyan-to-yellow depth ramp, generated locally.
    for y in range(height):
        for x in range(width):
            wave = (x / width * 0.22 + y / height * 0.16)
            pixels[x, y] = (int(42 + 40 * wave), int(20 + 65 * wave), int(85 + 95 * wave))
    draw = ImageDraw.Draw(image)
    frame = frames[len(frames) // 2]
    points = []
    for joint in frame["joints"]:
        x, y, depth = joint["xyz"]
        points.append((round(width / 2 + x * 170), round(height - 35 - y * 230), depth))
    for a, b in _BONES:
        draw.line((points[a][0], points[a][1], points[b][0], points[b][1]),
                  fill=(40, 235, 210), width=12)
    for x, y, _ in points:
        draw.ellipse((x - 10, y - 10, x + 10, y + 10), fill=(255, 190, 45))
    fd, name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".png", dir=str(path.parent))
    os.close(fd)
    temporary = Path(name)
    try:
        image.save(temporary, format="PNG", optimize=False)
        payload = temporary.read_bytes()
        _atomic_write(path, payload, overwrite=overwrite)
        return hashlib.sha256(payload).hexdigest()
    finally:
        if temporary.exists():
            temporary.unlink()


def run_sprite_generation_simulation(
    output_dir: str | Path,
    *,
    frame_count: int = 24,
    fps: int = 12,
    columns: int = 6,
    cell_size: int = 192,
    view: str = "isometric",
    allow_overwrite: bool = False,
    cancelled: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Generate deterministic synthetic motion and review artifacts on the CPU."""
    for name, value, low, high in (
        ("frame_count", frame_count, 2, 240),
        ("fps", fps, 1, 120),
        ("columns", columns, 1, 24),
        ("cell_size", cell_size, 64, 512),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"{name} must be an integer in {low}..{high}")
    if view not in {"front", "side", "top", "isometric"}:
        raise ValueError("view must be front, side, top, or isometric")
    raw = Path(output_dir).expanduser()
    if raw.is_symlink():
        raise ValueError("simulation output directory must not be a symlink")
    destination = raw.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    names = ["pose_frames.json", "sprite_atlas.png", "sprite_atlas.json",
             "depth_preview.png", "telemetry.json"]
    if not allow_overwrite and any((destination / name).exists() for name in names):
        raise FileExistsError("simulation output already exists; choose another directory or explicitly allow overwrite")

    started = time.perf_counter()
    frames = []
    for index in range(frame_count):
        if cancelled and cancelled():
            return {"cancelled": True, "frames_generated": len(frames)}
        frames.append(_pose(2 * math.pi * index / frame_count, index, fps))
    frame_payload = (json.dumps(frames, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
    _atomic_write(destination / "pose_frames.json", frame_payload, overwrite=allow_overwrite)
    if cancelled and cancelled():
        return {"cancelled": True, "frames_generated": len(frames)}

    atlas = render_pose_sprite_sheet(
        frames, destination / "sprite_atlas.png", columns=columns,
        cell_size=(cell_size, cell_size), view=view, allow_overwrite=allow_overwrite,
    )
    depth_hash = _depth_preview(frames, destination / "depth_preview.png", overwrite=allow_overwrite)
    elapsed = max(time.perf_counter() - started, 1e-9)
    telemetry = {
        "schema_version": 1,
        "mode": "offline_synthetic_simulation",
        "backend": "pillow_cpu",
        "hardware_acceleration": False,
        "camera_connected": False,
        "pose_model_loaded": False,
        "frame_count": frame_count,
        "source_fps": fps,
        "mean_joint_confidence": 0.98,
        "mean_valid_joints_per_frame": 17.0,
        "generation_seconds": round(elapsed, 6),
        "measured_processing_fps": round(frame_count / elapsed, 3),
        "sprite_sha256": atlas["image_sha256"],
        "depth_preview_sha256": depth_hash,
        "notes": [
            "Synthetic poses only; no live camera or Kinect device was accessed.",
            "Measured processing rate is local CPU wall-clock throughput, not a GPU benchmark.",
            "Depth preview is a procedural visualization, not sensor depth data.",
        ],
    }
    telemetry_bytes = (json.dumps(telemetry, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    _atomic_write(destination / "telemetry.json", telemetry_bytes, overwrite=allow_overwrite)
    return {
        "output_dir": str(destination),
        "frame_count": frame_count,
        "sprite_atlas": str(destination / "sprite_atlas.png"),
        "sprite_manifest": str(destination / "sprite_atlas.json"),
        "depth_preview": str(destination / "depth_preview.png"),
        "telemetry": telemetry,
    }
