"""Strict standard binary-little-endian 3D Gaussian PLY structural validator.

Supports float32 vertex properties and SH0-SH3 layouts. It does not render or
prove that a PLY came from a trusted reconstruction.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import math
import struct

@dataclass(frozen=True)
class GaussianPlyReport:
    vertex_count: int
    property_names: tuple[str, ...]
    sh_degree: int
    file_bytes: int
    bounds_min: tuple[float, float, float]
    bounds_max: tuple[float, float, float]
    max_quaternion_norm_error: float

def inspect_gaussian_ply(path: str | Path, *, max_vertices: int = 5_000_000,
                         max_bytes: int = 2_000_000_000,
                         quaternion_tolerance: float = 0.05) -> GaussianPlyReport:
    source = Path(path)
    size = source.stat().st_size
    if not source.is_file() or source.is_symlink() or size > max_bytes:
        raise ValueError("PLY must be a bounded regular non-symlink file")
    with source.open("rb") as stream:
        def line() -> list[str]:
            raw = stream.readline(65537)
            if not raw.endswith(b"\n") or stream.tell() > 1_048_576:
                raise ValueError("PLY header is truncated or exceeds 1 MiB")
            try:
                return raw.decode("ascii").strip().split()
            except UnicodeDecodeError as exc:
                raise ValueError("PLY header must be ASCII") from exc
        if line() != ["ply"] or line() != ["format", "binary_little_endian", "1.0"]:
            raise ValueError("only binary_little_endian PLY 1.0 is supported")
        count = None
        properties: list[str] = []
        while True:
            row = line()
            if row == ["end_header"]:
                break
            if not row or row[0] in {"comment", "obj_info"}:
                continue
            if len(row) == 3 and row[:2] == ["element", "vertex"] and count is None:
                try: count = int(row[2])
                except ValueError as exc: raise ValueError("invalid vertex count") from exc
                continue
            if len(row) == 3 and row[0] == "property" and row[1] in {"float", "float32"}:
                properties.append(row[2]); continue
            raise ValueError("unsupported PLY element or property declaration")
        offset = stream.tell()
        if count is None or count <= 0 or count > max_vertices:
            raise ValueError("vertex count is outside configured limits")
        if len(properties) != len(set(properties)):
            raise ValueError("duplicate PLY property names")
        required = {"x","y","z","opacity","rot_0","rot_1","rot_2","rot_3",
                    "f_dc_0","f_dc_1","f_dc_2","scale_0","scale_1","scale_2"}
        if not required.issubset(properties):
            raise ValueError(f"missing required Gaussian properties: {sorted(required-set(properties))}")
        rest = sorted((p for p in properties if p.startswith("f_rest_")),
                      key=lambda p: int(p.removeprefix("f_rest_")) if p.removeprefix("f_rest_").isdigit() else -1)
        if rest and rest != [f"f_rest_{i}" for i in range(len(rest))]:
            raise ValueError("SH properties must be contiguous and zero-indexed")
        if len(rest) not in (0, 9, 24, 45):
            raise ValueError("unsupported SH coefficient count; expected SH0-SH3")
        degree = (0, 9, 24, 45).index(len(rest))
        expected = offset + count * len(properties) * 4
        if expected != size:
            raise ValueError(f"PLY payload size mismatch: expected {expected}, got {size}")
        indices = {name: properties.index(name) for name in ("x","y","z","rot_0","rot_1","rot_2","rot_3")}
        low = [math.inf] * 3; high = [-math.inf] * 3; worst = 0.0
        stride = len(properties) * 4
        for base in range(0, count, 4096):
            n = min(4096, count-base)
            raw = stream.read(n*stride)
            if len(raw) != n*stride: raise ValueError("truncated PLY vertex payload")
            values = struct.iter_unpack("<" + "f"*len(properties), raw)
            for row in values:
                if not all(math.isfinite(v) for v in row):
                    raise ValueError(f"non-finite Gaussian value at vertex {base}")
                xyz = (row[indices["x"]],row[indices["y"]],row[indices["z"]])
                for axis, value in enumerate(xyz):
                    low[axis] = min(low[axis], value); high[axis] = max(high[axis], value)
                q = [row[indices[f"rot_{i}"]] for i in range(4)]
                error = abs(math.sqrt(sum(v*v for v in q))-1.0)
                worst = max(worst, error)
        if worst > quaternion_tolerance:
            raise ValueError(f"quaternion norm error {worst:.6g} exceeds tolerance")
    return GaussianPlyReport(count, tuple(properties), degree, size, tuple(low), tuple(high), worst)
