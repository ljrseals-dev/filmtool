"""Per-splat camera-frustum attribution (not occlusion or rendered visibility)."""
from __future__ import annotations
from dataclasses import dataclass
import math
from typing import Sequence
from .camera_calibration import CameraModel

@dataclass(frozen=True)
class CameraView:
    camera_id: str
    model: CameraModel
    world_to_camera: tuple[tuple[float,float,float,float],...]

@dataclass(frozen=True)
class FrustumAttribution:
    camera_id: str
    visible_indices: tuple[int,...]
    rejected_behind_camera: int
    rejected_outside_frame: int

def attribute_frustum_visibility(points: Sequence[Sequence[float]], views: Sequence[CameraView], *,
                                 margin_px: float=0.0) -> tuple[FrustumAttribution,...]:
    """Attribute points inside each calibrated camera frustum; does not model occlusion."""
    if not views or not math.isfinite(margin_px) or margin_px < 0:
        raise ValueError("views and a finite non-negative margin are required")
    output=[]
    for view in views:
        if not view.camera_id or len(view.world_to_camera)!=4 or any(len(row)!=4 for row in view.world_to_camera):
            raise ValueError("camera id and 4x4 world-to-camera transform are required")
        matrix=view.world_to_camera
        if any(not math.isfinite(float(v)) for row in matrix for v in row):
            raise ValueError("camera transform must be finite")
        visible=[]; behind=0; outside=0
        for index,point in enumerate(points):
            if len(point)!=3 or any(not math.isfinite(float(v)) for v in point):
                raise ValueError("splat coordinates must be finite 3D points")
            x,y,z=map(float,point)
            camera=tuple(sum(matrix[r][c]* (x,y,z,1.0)[c] for c in range(4)) for r in range(3))
            cx,cy,cz=camera
            if cz<=0:
                behind+=1; continue
            px=view.model.fx*cx/cz+view.model.cx
            py=view.model.fy*cy/cz+view.model.cy
            if -margin_px<=px<view.model.width+margin_px and -margin_px<=py<view.model.height+margin_px:
                visible.append(index)
            else:
                outside+=1
        output.append(FrustumAttribution(view.camera_id,tuple(visible),behind,outside))
    return tuple(output)
