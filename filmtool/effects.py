"""Per-clip effects stored in clip.metadata["filmtool"]["effects"].

Each parameter is a number, or {"keys": [{"time", "value", "in_handle",
"out_handle"}]} with time in seconds from the start of the clip. Values are
sampled once, at the clip midpoint (no per-frame animation yet).

opacity 0..1; x, y pixels from centre; scale > 0; rotate degrees clockwise;
brightness -1..1; contrast (1 = unchanged); saturation (1 = unchanged).
"""
from __future__ import annotations

from typing import Any

from .keyframes import Keyframe, KeyframeTrack

DEFAULTS = {
    "opacity": 1.0, "x": 0.0, "y": 0.0, "scale": 1.0, "rotate": 0.0,
    "brightness": 0.0, "contrast": 1.0, "saturation": 1.0,
}


def set_effects(clip, **params: Any) -> None:
    """Store effects on a clip. KeyframeTrack values are serialised."""
    unknown = set(params) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"unknown effect(s): {sorted(unknown)}")
    data: dict[str, Any] = {}
    for name, value in params.items():
        if isinstance(value, KeyframeTrack):
            keys = []
            for k in value.keys:
                key: dict[str, Any] = {"time": k.time, "value": k.value}
                if k.in_handle is not None:
                    key["in_handle"] = list(k.in_handle)
                if k.out_handle is not None:
                    key["out_handle"] = list(k.out_handle)
                keys.append(key)
            data[name] = {"keys": keys}
        else:
            data[name] = float(value)
    if "filmtool" not in clip.metadata:
        clip.metadata["filmtool"] = {}
    clip.metadata["filmtool"]["effects"] = data


def _handle(value):
    return None if value is None else (float(value[0]), float(value[1]))


def evaluate_effects(clip, t: float) -> dict[str, float]:
    """All effect values at clip-local time t, with defaults filled in."""
    out = dict(DEFAULTS)
    meta = clip.metadata.get("filmtool") or {}
    for name, value in (meta.get("effects") or {}).items():
        if name not in DEFAULTS:
            raise ValueError(f"unknown effect: {name}")
        if hasattr(value, "keys"):
            track = KeyframeTrack([
                Keyframe(float(k["time"]), float(k["value"]),
                         _handle(k.get("in_handle")),
                         _handle(k.get("out_handle")))
                for k in value["keys"]
            ])
            if not track.keys:
                continue
            out[name] = track.value_at(t)
        else:
            out[name] = float(value)
    if out["scale"] <= 0:
        raise ValueError("scale must be > 0")
    out["opacity"] = min(1.0, max(0.0, out["opacity"]))
    return out
