"""Non-identifying multi-view geometry consistency utilities."""
from __future__ import annotations
from dataclasses import dataclass
import math
from typing import Sequence

@dataclass(frozen=True)
class MultiViewConsistency:
    correspondence_count: int
    mean_spread: float
    max_spread: float
    passed: bool

def assess_correspondence_consistency(view_points: Sequence[Sequence[Sequence[float]]], *,
                                      max_spread: float) -> MultiViewConsistency:
    """Measure 3D spread for indexed correspondences; no person/identity semantics."""
    if len(view_points) < 2 or not math.isfinite(max_spread) or max_spread < 0:
        raise ValueError("at least two views and a finite non-negative spread limit are required")
    count=len(view_points[0])
    if count == 0 or any(len(view) != count for view in view_points):
        raise ValueError("each view must contain the same non-zero correspondence count")
    spreads=[]
    for index in range(count):
        points=[]
        for view in view_points:
            point=view[index]
            if len(point)!=3 or any(not math.isfinite(float(v)) for v in point):
                raise ValueError("correspondences must be finite 3D points")
            points.append(tuple(map(float,point)))
        centroid=tuple(sum(p[axis] for p in points)/len(points) for axis in range(3))
        spreads.append(math.sqrt(sum(sum((p[a]-centroid[a])**2 for a in range(3)) for p in points)/len(points)))
    mean=sum(spreads)/len(spreads)
    maximum=max(spreads)
    return MultiViewConsistency(count,mean,maximum,maximum<=max_spread)
