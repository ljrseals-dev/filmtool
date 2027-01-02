"""Small deterministic geometry validators; no implicit reconstruction."""
from __future__ import annotations
from dataclasses import dataclass
import math
from typing import Iterable, Sequence

@dataclass(frozen=True)
class Bounds3D:
    minimum: tuple[float,float,float]
    maximum: tuple[float,float,float]

def validate_points(points: Iterable[Sequence[float]], *, max_points: int = 10_000_000) -> Bounds3D:
    lo=[math.inf]*3; hi=[-math.inf]*3; count=0
    for point in points:
        if len(point) != 3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in point):
            raise ValueError("each geometry point must contain three finite numbers")
        count += 1
        if count > max_points: raise ValueError("point count exceeds configured budget")
        for i,v in enumerate(point): lo[i]=min(lo[i],float(v)); hi[i]=max(hi[i],float(v))
    if not count: raise ValueError("geometry must contain at least one point")
    return Bounds3D(tuple(lo),tuple(hi))
