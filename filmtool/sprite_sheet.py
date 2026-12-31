"""Deterministic orthographic sprite-sheet rendering for timestamped 3D pose sequences.

This is a lightweight 3D stick-skeleton renderer, not a photorealistic mesh or
skinned-character renderer. It uses one sequence-wide camera fit to avoid
per-frame scale jitter and preserves source presentation timestamps.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable

from .motion import _validate_frame


def _project(x: float, y: float, z: float, view: str) -> tuple[float, float, float]:
    if view == "front":
        return x, -z, y
    if view == "side":
        return y, -z, x
    if view == "top":
        return x, -y, z
    # Fixed isometric camera: stable for every frame in the sequence.
    horizontal = (x - y) * 0.7071067811865476
    vertical = (x + y) * 0.4082482904638631 - z * 0.8164965809277261
    depth = (x + y + z) * 0.5773502691896258
    return horizontal, vertical, depth


def _atomic_write(path: Path, payload: bytes, *, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(path)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists() and not overwrite:
            raise FileExistsError(path)
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def render_pose_sprite_sheet(
    frames: Iterable[dict[str, Any]],
    output_path: str | Path,
    *,
    columns: int = 4,
    cell_size: tuple[int, int] = (256, 256),
    view: str = "isometric",
    padding: int = 18,
    background: tuple[int, int, int, int] = (0, 0, 0, 0),
    allow_overwrite: bool = False,
) -> dict[str, Any]:
    """Render 17-joint camera-space poses into a PNG atlas plus JSON manifest.

    The camera fit is computed once over the complete sequence. PTS and rational
    time bases are copied verbatim to the manifest. Pillow is an optional extra.
    """
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError("sprite rendering requires Pillow; install filmtool[sprite]") from exc

    sequence = list(frames)
    if not sequence:
        raise ValueError("pose sequence must contain at least one frame")
    if len(sequence) > 4096:
        raise ValueError("pose sequence exceeds the 4096-frame safety limit")
    if isinstance(columns, bool) or not isinstance(columns, int) or not 1 <= columns <= 64:
        raise ValueError("columns must be an integer in 1..64")
    if (not isinstance(cell_size, tuple) or len(cell_size) != 2
        or any(isinstance(v, bool) or not isinstance(v, int) or not 32 <= v <= 2048 for v in cell_size)):
        raise ValueError("cell_size must contain two integers in 32..2048")
    if view not in {"front", "side", "top", "isometric"}:
        raise ValueError("view must be front, side, top, or isometric")
    if isinstance(padding, bool) or not isinstance(padding, int) or padding < 0 or padding * 2 >= min(cell_size):
        raise ValueError("padding must be non-negative and less than half the cell size")
    if (not isinstance(background, tuple) or len(background) != 4
        or any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 255 for v in background)):
        raise ValueError("background must be an RGBA tuple of byte values")

    validated = []
    previous = None
    projected_points = []
    for index, frame in enumerate(sequence):
        timestamp, joints, bones = _validate_frame(frame, index)
        if previous is not None and timestamp <= previous:
            raise ValueError("pose timestamps must be strictly increasing")
        previous = timestamp
        points = []
        for joint in joints:
            xyz = joint.get("xyz")
            points.append(None if xyz is None else _project(float(xyz[0]), float(xyz[1]), float(xyz[2]), view))
        projected_points.extend(point for point in points if point is not None)
        validated.append((timestamp, joints, bones, points, frame["source"]))

    if not projected_points:
        raise ValueError("pose sequence contains no valid joint coordinates")
    min_x = min(p[0] for p in projected_points)
    max_x = max(p[0] for p in projected_points)
    min_y = min(p[1] for p in projected_points)
    max_y = max(p[1] for p in projected_points)
    span_x = max(max_x - min_x, 1e-6)
    span_y = max(max_y - min_y, 1e-6)
    cell_w, cell_h = cell_size
    usable_w, usable_h = cell_w - 2 * padding, cell_h - 2 * padding
    scale = min(usable_w / span_x, usable_h / span_y)
    center_x, center_y = (min_x + max_x) / 2, (min_y + max_y) / 2

    rows = math.ceil(len(validated) / columns)
    width, height = columns * cell_w, rows * cell_h
    if width * height > 100_000_000:
        raise ValueError("sprite sheet exceeds the 100-megapixel safety limit")
    sheet = Image.new("RGBA", (width, height), background)
    draw = ImageDraw.Draw(sheet)
    records = []
    for index, (timestamp, joints, bones, points, source) in enumerate(validated):
        col, row = index % columns, index // columns
        origin_x, origin_y = col * cell_w, row * cell_h
        screen = []
        for point in points:
            if point is None:
                screen.append(None)
            else:
                px = origin_x + cell_w / 2 + (point[0] - center_x) * scale
                py = origin_y + cell_h / 2 + (point[1] - center_y) * scale
                screen.append((round(px), round(py)))
        for a, b in bones:
            if screen[a] is not None and screen[b] is not None:
                draw.line((screen[a], screen[b]), fill=(210, 224, 244, 235), width=max(2, cell_w // 128))
        for joint_index, (joint, point) in enumerate(zip(joints, screen)):
            if point is None:
                continue
            radius = max(3, cell_w // 64)
            confidence = float(joint["conf"])
            alpha = round(100 + 155 * confidence)
            color = (100, 205, 255, alpha)
            x, y = point
            draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color,
                         outline=(245, 250, 255, 255), width=1)
        records.append({
            "sheet_frame": index,
            "source_frame_index": source.get("frame_index", index),
            "pts": source["pts"],
            "time_base": source["time_base"],
            "timestamp_seconds": float(timestamp),
            "cell": {"x": col * cell_w, "y": row * cell_h, "width": cell_w, "height": cell_h},
            "valid_joint_count": sum(point is not None for point in points),
        })

    destination = Path(output_path).expanduser()
    if destination.suffix.lower() != ".png":
        raise ValueError("output_path must use the .png extension")
    if destination.is_symlink():
        raise ValueError("sprite output must not be a symlink")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and not allow_overwrite:
        raise FileExistsError(destination)
    fd, temp_name = tempfile.mkstemp(prefix=f".{destination.stem}.", suffix=".png", dir=str(destination.parent))
    os.close(fd)
    temp = Path(temp_name)
    try:
        sheet.save(temp, format="PNG", optimize=False)
        image_bytes = temp.read_bytes()
        image_hash = hashlib.sha256(image_bytes).hexdigest()
        if destination.exists() and not allow_overwrite:
            raise FileExistsError(destination)
        os.replace(temp, destination)
    finally:
        if temp.exists():
            temp.unlink()

    manifest = {
        "schema_version": 1,
        "renderer": "filmtool.pose_sprite_sheet",
        "representation": "orthographic 3D joint-and-bone skeleton raster",
        "view": view,
        "cell_size": [cell_w, cell_h],
        "columns": columns,
        "rows": rows,
        "sheet_size": [width, height],
        "frame_count": len(records),
        "image_file": destination.name,
        "image_sha256": image_hash,
        "frames": records,
        "limitations": ["not a reconstructed mesh", "not a skinned rig", "not photorealistic"],
    }
    manifest_bytes = (json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    manifest_path = destination.with_suffix(".json")
    _atomic_write(manifest_path, manifest_bytes, overwrite=allow_overwrite)
    return {
        "image_path": str(destination),
        "image_sha256": image_hash,
        "manifest_path": str(manifest_path),
        "frame_count": len(records),
        "sheet_size": [width, height],
        "view": view,
    }
