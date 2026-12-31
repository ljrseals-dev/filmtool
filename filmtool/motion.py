"""Export validated camera-space pose sequences as portable 3D skeleton assets."""
from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable

from .provenance import append_event


def _validate_frame(frame: dict[str, Any], position: int) -> tuple[Fraction, list[dict[str, Any]], list[list[int]]]:
    if not isinstance(frame, dict):
        raise ValueError(f"pose frame {position} must be an object")
    source = frame.get("source", {})
    if not isinstance(source, dict):
        raise ValueError(f"pose frame {position} source metadata must be an object")
    if source.get("coordinate_frame") != "camera" or source.get("units") != "metres":
        raise ValueError(f"pose frame {position} must declare camera coordinates in metres")
    pts = source.get("pts")
    time_base = source.get("time_base")
    if isinstance(pts, bool) or not isinstance(pts, int) or not isinstance(time_base, str):
        raise ValueError(f"pose frame {position} requires integer PTS and rational time_base")
    try:
        timestamp = Fraction(pts) * Fraction(time_base)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"pose frame {position} has invalid time_base") from exc
    joints = frame.get("joints")
    if not isinstance(joints, list) or len(joints) != 17:
        raise ValueError(f"pose frame {position} must contain exactly 17 joints")
    for index, joint in enumerate(joints):
        if not isinstance(joint, dict) or not isinstance(joint.get("name"), str):
            raise ValueError(f"pose frame {position} joint {index} is malformed")
        xyz = joint.get("xyz")
        if xyz is not None and (
            not isinstance(xyz, list) or len(xyz) != 3
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in xyz)
        ):
            raise ValueError(f"pose frame {position} joint {index} has invalid coordinates")
        confidence = joint.get("conf")
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
            raise ValueError(f"pose frame {position} joint {index} has invalid confidence")
    bones = frame.get("bones", [])
    if not isinstance(bones, list):
        raise ValueError(f"pose frame {position} bones must be a list")
    normalized_bones: list[list[int]] = []
    for edge in bones:
        if (not isinstance(edge, list) or len(edge) != 2
            or any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v < 17 for v in edge)):
            raise ValueError(f"pose frame {position} contains an invalid bone index")
        normalized_bones.append(edge)
    return timestamp, joints, normalized_bones


def _ply_bytes(joints: list[dict[str, Any]], bones: list[list[int]]) -> bytes:
    valid: dict[int, int] = {}
    vertices: list[tuple[float, float, float, float, int]] = []
    for joint_index, joint in enumerate(joints):
        xyz = joint.get("xyz")
        if xyz is None:
            continue
        valid[joint_index] = len(vertices)
        vertices.append((float(xyz[0]), float(xyz[1]), float(xyz[2]),
                         float(joint["conf"]), joint_index))
    edges = [(valid[a], valid[b], a, b) for a, b in bones if a in valid and b in valid]
    lines = [
        "ply", "format ascii 1.0",
        f"element vertex {len(vertices)}",
        "property float x", "property float y", "property float z",
        "property float confidence", "property int joint_index",
        f"element edge {len(edges)}",
        "property int vertex1", "property int vertex2",
        "property int joint_a", "property int joint_b",
        "end_header",
    ]
    lines.extend(f"{x:.8f} {y:.8f} {z:.8f} {confidence:.6f} {joint_index}"
                 for x, y, z, confidence, joint_index in vertices)
    lines.extend(f"{a} {b} {joint_a} {joint_b}" for a, b, joint_a, joint_b in edges)
    return ("\n".join(lines) + "\n").encode("ascii")


def _atomic_write(path: Path, content: bytes, *, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(path)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists() and not overwrite:
            raise FileExistsError(path)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def export_pose_sequence(
    frames: Iterable[dict[str, Any]],
    output_dir: str | Path,
    *,
    project_root: str | Path | None = None,
    artifact_id: str = "pose-sequence",
    allow_overwrite: bool = False,
) -> dict[str, Any]:
    """Write one PLY point/edge skeleton per frame plus a timestamped JSON manifest.

    The PLY assets are camera-space metre geometry suitable for inspection in
    Blender/MeshLab or downstream rigging. They are not a skinned character mesh.
    """
    sequence = list(frames)
    if not sequence:
        raise ValueError("pose sequence must contain at least one frame")
    validated = []
    previous: Fraction | None = None
    for index, frame in enumerate(sequence):
        timestamp, joints, bones = _validate_frame(frame, index)
        if previous is not None and timestamp <= previous:
            raise ValueError("pose frame timestamps must be strictly increasing")
        previous = timestamp
        validated.append((timestamp, joints, bones, frame.get("source", {})))
    raw_destination = Path(output_dir).expanduser()
    if raw_destination.is_symlink():
        raise ValueError("output directory must not be a symlink")
    destination = raw_destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    records = []
    for index, (timestamp, joints, bones, source) in enumerate(validated):
        name = f"frame_{index:06d}.ply"
        path = destination / name
        payload = _ply_bytes(joints, bones)
        digest = hashlib.sha256(payload).hexdigest()
        _atomic_write(path, payload, overwrite=allow_overwrite)
        record = {
            "frame_index": source.get("frame_index", index),
            "pts": source["pts"],
            "time_base": source["time_base"],
            "timestamp_seconds": float(timestamp),
            "ply_file": name,
            "ply_sha256": digest,
            "valid_joint_count": sum(joint.get("xyz") is not None for joint in joints),
            "bone_count": sum(1 for a, b in bones if joints[a].get("xyz") is not None and joints[b].get("xyz") is not None),
            "source": source,
        }
        records.append(record)
        if project_root is not None:
            append_event(
                project_root, "pose.sequence_frame_exported",
                artifact_id=f"{artifact_id}:frame:{index}",
                source_sha256=source.get("input_depth_sha256"),
                output_sha256=digest,
                details=record,
            )
    manifest = {
        "schema_version": 1,
        "artifact_id": artifact_id,
        "coordinate_frame": "camera",
        "units": "metres",
        "representation": "17-joint skeleton points and bone edges",
        "frame_count": len(records),
        "frames": records,
    }
    manifest_bytes = (json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    manifest_path = destination / "sequence.json"
    manifest_hash = hashlib.sha256(manifest_bytes).hexdigest()
    _atomic_write(manifest_path, manifest_bytes, overwrite=allow_overwrite)
    if project_root is not None:
        append_event(project_root, "pose.sequence_manifest_exported",
                     artifact_id=artifact_id, output_sha256=manifest_hash,
                     details={"manifest_path": str(manifest_path), "frame_count": len(records)})
    return {"manifest_path": str(manifest_path), "manifest_sha256": manifest_hash,
            "frame_count": len(records), "frames": records}
