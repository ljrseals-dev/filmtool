"""
Keyframe evaluation with cubic-bezier interpolation.

Handles are first-class data (not UI state).  The renderer asks the
timeline “what is the value at t?” rather than mutating global state.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class Keyframe:
    """A single keyframe with optional bezier control handles.

    Parameters
    ----------
    time :
        Absolute time in seconds.
    value :
        Property value at *time*.
    in_handle :
        Relative (dx, dy) control point arriving into this key.
        ``None`` means a default gentle ease-in.
    out_handle :
        Relative (dx, dy) control point leaving this key.
        ``None`` means a default gentle ease-out.
    """

    time: float
    value: float
    in_handle: tuple[float, float] | None = None
    out_handle: tuple[float, float] | None = None


def _cubic_bezier(
    t: float,
    p1: tuple[float, float],
    p2: tuple[float, float],
) -> float:
    """Evaluate y for x=t on a cubic Bezier with P0=(0,0), P3=(1,1).

    Uses Newton–Raphson with a bisection fallback so the result is stable
    even for extreme control points that would otherwise cause overshoot.
    """
    # Clamp input
    t = max(0.0, min(1.0, t))

    def bezier_x(u: float) -> float:
        return (
            3 * (1 - u) ** 2 * u * p1[0]
            + 3 * (1 - u) * u**2 * p2[0]
            + u**3
        )

    def bezier_dx(u: float) -> float:
        return (
            3 * (1 - u) ** 2 * p1[0]
            + 6 * (1 - u) * u * (p2[0] - p1[0])
            + 3 * u**2 * (1 - p2[0])
        )

    def bezier_y(u: float) -> float:
        return (
            3 * (1 - u) ** 2 * u * p1[1]
            + 3 * (1 - u) * u**2 * p2[1]
            + u**3
        )

    # Newton–Raphson
    u = t
    for _ in range(12):
        x = bezier_x(u)
        dx = bezier_dx(u)
        if abs(dx) < 1e-9:
            break
        u -= (x - t) / dx
        u = max(0.0, min(1.0, u))
        if abs(x - t) < 1e-9:
            break
    else:
        # Bisection fallback
        lo, hi = 0.0, 1.0
        for _ in range(24):
            mid = (lo + hi) * 0.5
            if bezier_x(mid) < t:
                lo = mid
            else:
                hi = mid
        u = (lo + hi) * 0.5

    return bezier_y(u)


class KeyframeTrack:
    """Ordered collection of keyframes that can be evaluated at any time."""

    def __init__(self, keys: Sequence[Keyframe] | None = None) -> None:
        self._keys: list[Keyframe] = sorted(keys or [], key=lambda k: k.time)

    @property
    def keys(self) -> list[Keyframe]:
        return list(self._keys)

    def add(self, key: Keyframe) -> None:
        self._keys.append(key)
        self._keys.sort(key=lambda k: k.time)

    def value_at(self, t: float) -> float:
        """Return the interpolated property value at time *t* (seconds)."""
        if not self._keys:
            return 0.0
        if t <= self._keys[0].time:
            return self._keys[0].value
        if t >= self._keys[-1].time:
            return self._keys[-1].value

        for a, b in zip(self._keys, self._keys[1:]):
            if a.time <= t <= b.time:
                span = b.time - a.time
                norm = (t - a.time) / span if span else 0.0
                # Default handles produce a smooth ease-in/ease-out
                p1 = a.out_handle or (0.33, 0.0)
                p2 = b.in_handle or (0.67, 1.0)
                # Normalise handle coordinates into [0,1] domain
                # Handles are stored relative; convert to absolute Bezier points
                p1_abs = (p1[0], p1[1]) if abs(p1[0]) <= 1.0 else (0.33, 0.0)
                p2_abs = (p2[0], p2[1]) if abs(p2[0]) <= 1.0 else (0.67, 1.0)
                eased = _cubic_bezier(norm, p1_abs, p2_abs)
                return a.value + (b.value - a.value) * eased

        return self._keys[-1].value

    def to_list(self) -> list[dict]:
        """Serialise for OTIO metadata / JSON."""
        result = []
        for k in self._keys:
            d: dict = {"time": k.time, "value": k.value}
            if k.in_handle is not None:
                d["in_handle"] = list(k.in_handle)
            if k.out_handle is not None:
                d["out_handle"] = list(k.out_handle)
            result.append(d)
        return result

    @classmethod
    def from_list(cls, data: list[dict]) -> "KeyframeTrack":
        keys = []
        for d in data:
            keys.append(
                Keyframe(
                    time=d["time"],
                    value=d["value"],
                    in_handle=tuple(d["in_handle"]) if "in_handle" in d else None,
                    out_handle=tuple(d["out_handle"]) if "out_handle" in d else None,
                )
            )
        return cls(keys)
