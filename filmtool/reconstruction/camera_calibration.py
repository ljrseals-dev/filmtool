"""Camera projection and reprojection-error primitives."""
from __future__ import annotations
from dataclasses import dataclass
import math
from typing import Sequence

@dataclass(frozen=True)
class CameraModel:
    fx: float
    fy: float
    cx: float
    cy: float
    width: int
    height: int
    def __post_init__(self):
        if any(not math.isfinite(v) or v <= 0 for v in (self.fx,self.fy)):
            raise ValueError("focal lengths must be finite and positive")
        if any(not math.isfinite(v) for v in (self.cx,self.cy)):
            raise ValueError("principal point must be finite")
        if type(self.width) is not int or type(self.height) is not int or min(self.width,self.height)<=0:
            raise ValueError("image dimensions must be positive integers")

def reprojection_error(camera: CameraModel, camera_points: Sequence[Sequence[float]],
                       observed_pixels: Sequence[Sequence[float]]) -> dict[str,float]:
    if len(camera_points) != len(observed_pixels) or not camera_points:
        raise ValueError("point and observation arrays must have equal non-zero length")
    errors=[]
    for xyz, observed in zip(camera_points,observed_pixels):
        if len(xyz)!=3 or len(observed)!=2 or any(not math.isfinite(float(v)) for v in (*xyz,*observed)):
            raise ValueError("invalid projection coordinates")
        x,y,z=map(float,xyz)
        if z <= 0: raise ValueError("camera-space depth must be positive")
        px=camera.fx*x/z+camera.cx; py=camera.fy*y/z+camera.cy
        errors.append(math.hypot(px-float(observed[0]),py-float(observed[1])))
    return {"mean_px":sum(errors)/len(errors),"max_px":max(errors),"rms_px":math.sqrt(sum(e*e for e in errors)/len(errors))}
