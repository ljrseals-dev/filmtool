"""Cubic-bezier keyframe evaluation. No numpy dependency."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Keyframe:
    """A keyframe on a normalized cubic-bezier timing function.

    Handles are control points of the *normalized* cubic-bezier curve:
        P0 = (0, 0), P1 = out_handle, P2 = in_handle, P3 = (1, 1)
    x must be in [0, 1]; y is typically in [0, 1] (overshoot is allowed).
    """
    time: float
    value: float
    in_handle: tuple[float, float] | None = None
    out_handle: tuple[float, float] | None = None


def _bezier_x(u: float, p1x: float, p2x: float) -> float:
    return 3 * (1 - u) ** 2 * u * p1x + 3 * (1 - u) * u ** 2 * p2x + u ** 3


def _bezier_y(u: float, p1y: float, p2y: float) -> float:
    return 3 * (1 - u) ** 2 * u * p1y + 3 * (1 - u) * u ** 2 * p2y + u ** 3


def _bezier_dx(u: float, p1x: float, p2x: float) -> float:
    return (
        3 * (1 - u) ** 2 * p1x
        + 6 * (1 - u) * u * (p2x - p1x)
        + 3 * u ** 2 * (1 - p2x)
    )


def cubic_bezier(t: float,
                 p1: tuple[float, float],
                 p2: tuple[float, float]) -> float:
    """Evaluate y for x=t on a cubic bezier with P0=(0,0), P3=(1,1).

    Uses Newton–Raphson with bisection fallback for robustness.
    """
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0

    p1x, p1y = p1
    p2x, p2y = p2
    u = t
    for _ in range(8):
        x = _bezier_x(u, p1x, p2x)
        dx = _bezier_dx(u, p1x, p2x)
        if abs(dx) < 1e-6:
            break
        u -= (x - t) / dx
        u = max(0.0, min(1.0, u))

    # Verify residual; fall back to bisection if Newton drifted.
    if abs(_bezier_x(u, p1x, p2x) - t) > 1e-4:
        lo, hi = 0.0, 1.0
        for _ in range(40):
            mid = (lo + hi) / 2.0
            if _bezier_x(mid, p1x, p2x) < t:
                lo = mid
            else:
                hi = mid
        u = (lo + hi) / 2.0

    return _bezier_y(u, p1y, p2y)


class KeyframeTrack:
    """A time→value curve with cubic-bezier easing between adjacent keys."""

    def __init__(self, keys: list[Keyframe] | None = None):
        self._keys: list[Keyframe] = sorted(keys or [], key=lambda k: k.time)

    @property
    def keys(self) -> list[Keyframe]:
        return list(self._keys)

    def value_at(self, t: float) -> float:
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
                p1 = a.out_handle or (0.33, 0.33)
                p2 = b.in_handle or (0.67, 0.67)
                eased = cubic_bezier(norm, p1, p2)
                return a.value + (b.value - a.value) * eased
        return self._keys[-1].value
