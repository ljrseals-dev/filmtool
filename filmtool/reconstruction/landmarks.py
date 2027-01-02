"""Validated landmark geometry; coordinates carry no identity semantics."""
from dataclasses import dataclass
import math
@dataclass(frozen=True)
class LandmarkSet:
    points: tuple[tuple[float,float],...]
    coordinate_space: str
    source_model: str
def validate_landmarks(points, *, coordinate_space: str, source_model: str, min_points: int=1, max_points: int=10000) -> LandmarkSet:
    if coordinate_space not in {"pixel","normalized"} or not source_model: raise ValueError("coordinate_space and source_model must be explicit")
    values=tuple(tuple(p) for p in points)
    if not min_points <= len(values) <= max_points: raise ValueError("landmark count outside configured limits")
    for p in values:
        if len(p)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in p): raise ValueError("landmarks must be finite 2D coordinate pairs")
        if coordinate_space=="normalized" and any(v<0 or v>1 for v in p): raise ValueError("normalized landmarks must be in [0,1]")
    return LandmarkSet(values,coordinate_space,source_model)
