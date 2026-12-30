"""Non-destructive per-clip effects and deterministic keyframe expressions.

Keyframe times are clip-local seconds. The FFmpeg flattener converts each
Bezier segment into a bounded piecewise-linear expression evaluated on every
output frame. Static parameters remain ordinary numeric values.
"""
from __future__ import annotations

import math
from typing import Any

from .keyframes import Keyframe, KeyframeTrack

DEFAULTS = {
    "opacity": 1.0, "x": 0.0, "y": 0.0, "scale": 1.0, "rotate": 0.0,
    "brightness": 0.0, "contrast": 1.0, "saturation": 1.0,
}
RANGES = {
    "brightness": (-1.0, 1.0),
    "contrast": (0.0, 3.0),
    "saturation": (0.0, 3.0),
    "opacity": (0.0, 1.0),
}
_EXPRESSION_SUBDIVISIONS = 16
_MAX_KEYFRAMES = 64


def _metadata_effects(clip) -> dict[str, Any]:
    metadata = clip.metadata.get("filmtool")
    if metadata is None:
        return {}
    if not hasattr(metadata, "get"):
        raise ValueError("filmtool metadata must be a mapping")
    effects = metadata.get("effects") or {}
    if not hasattr(effects, "get"):
        raise ValueError("filmtool effects metadata must be a mapping")
    return effects


def _handle(value):
    if value is None:
        return None
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError("keyframe handles must contain two numeric coordinates")
    x, y = float(value[0]), float(value[1])
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("keyframe handle coordinates must be finite")
    if not 0.0 <= x <= 1.0:
        raise ValueError("keyframe handle x coordinates must be between 0 and 1")
    return (x, y)


def _validate_key(name: str, time: float, value: float, previous: float | None) -> None:
    if not math.isfinite(time) or time < 0:
        raise ValueError(f"{name} keyframe time must be finite and non-negative")
    if previous is not None and time <= previous:
        raise ValueError(f"{name} keyframe times must be strictly increasing")
    if not math.isfinite(value):
        raise ValueError(f"{name} keyframe value must be finite")
    if name in RANGES and not RANGES[name][0] <= value <= RANGES[name][1]:
        low, high = RANGES[name]
        raise ValueError(f"{name} must be between {low} and {high}")
    if name == "scale" and value <= 0:
        raise ValueError("scale must be > 0")


def _track_from_metadata(name: str, value: Any) -> KeyframeTrack:
    if not hasattr(value, "get"):
        raise ValueError(f"{name} keyframe data must be a mapping")
    raw_keys = value.get("keys")
    if isinstance(raw_keys, (str, bytes)) or not hasattr(raw_keys, "__iter__"):
        raise ValueError(f"{name} keyframes must be a sequence")
    raw_keys = list(raw_keys)
    if len(raw_keys) > _MAX_KEYFRAMES:
        raise ValueError(f"{name} supports at most {_MAX_KEYFRAMES} keyframes")
    keys = []
    previous = None
    for raw in raw_keys:
        if not hasattr(raw, "get"):
            raise ValueError(f"{name} keyframe must be a mapping")
        time = float(raw["time"])
        numeric = float(raw["value"])
        _validate_key(name, time, numeric, previous)
        previous = time
        keys.append(Keyframe(
            time, numeric,
            _handle(raw.get("in_handle")),
            _handle(raw.get("out_handle")),
        ))
    return KeyframeTrack(keys)


def set_effects(clip, **params: Any) -> None:
    """Store validated effect parameters on an OTIO clip."""
    unknown = set(params) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"unknown effect(s): {sorted(unknown)}")
    data: dict[str, Any] = {}
    for name, value in params.items():
        if isinstance(value, KeyframeTrack):
            keys = []
            previous = None
            for k in value.keys:
                time, numeric = float(k.time), float(k.value)
                _validate_key(name, time, numeric, previous)
                previous = time
                in_handle = _handle(k.in_handle)
                out_handle = _handle(k.out_handle)
                key: dict[str, Any] = {"time": time, "value": numeric}
                if in_handle is not None:
                    key["in_handle"] = list(in_handle)
                if out_handle is not None:
                    key["out_handle"] = list(out_handle)
                keys.append(key)
            if len(keys) > _MAX_KEYFRAMES:
                raise ValueError(f"{name} supports at most {_MAX_KEYFRAMES} keyframes")
            data[name] = {"keys": keys}
        else:
            numeric = float(value)
            if not math.isfinite(numeric):
                raise ValueError(f"{name} must be finite")
            if name in RANGES and not RANGES[name][0] <= numeric <= RANGES[name][1]:
                low, high = RANGES[name]
                raise ValueError(f"{name} must be between {low} and {high}")
            if name == "scale" and numeric <= 0:
                raise ValueError("scale must be > 0")
            data[name] = numeric
    metadata = clip.metadata.get("filmtool")
    if metadata is None:
        metadata = {}
    elif not hasattr(metadata, "items"):
        raise ValueError("filmtool metadata must be a mapping")
    else:
        metadata = dict(metadata.items())
    metadata["effects"] = data
    clip.metadata["filmtool"] = metadata


def is_animated_effect(clip, name: str) -> bool:
    if name not in DEFAULTS:
        raise ValueError(f"unknown effect: {name}")
    value = _metadata_effects(clip).get(name)
    if not hasattr(value, "get"):
        return False
    raw_keys = value.get("keys")
    if isinstance(raw_keys, (str, bytes)) or not hasattr(raw_keys, "__len__"):
        return False
    return len(raw_keys) > 0


def _sample_track(track: KeyframeTrack, subdivisions: int = _EXPRESSION_SUBDIVISIONS):
    keys = track.keys
    if len(keys) <= 1:
        return [(keys[0].time, keys[0].value)] if keys else []
    samples = []
    for left, right in zip(keys, keys[1:]):
        span = right.time - left.time
        if span <= 0:
            raise ValueError("keyframe times must be strictly increasing")
        for index in range(subdivisions):
            sample_time = left.time + span * index / subdivisions
            samples.append((sample_time, track.value_at(sample_time)))
    samples.append((keys[-1].time, keys[-1].value))
    return samples


def _number(value: float) -> str:
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError("effect expression values must be finite")
    return format(numeric, ".12g")


def effect_expression(clip, name: str, time_variable: str = "t", offset: float = 0.0) -> str:
    """Build a per-frame FFmpeg expression for a static or keyframed effect.

    Bezier curves are sampled at 16 deterministic subdivisions per key interval;
    FFmpeg evaluates the resulting piecewise-linear expression for every frame.
    Offset accounts for incoming transition handles before clip-local time zero.
    """
    if name not in DEFAULTS:
        raise ValueError(f"unknown effect: {name}")
    if time_variable not in ("t", "T"):
        raise ValueError("time_variable must be 't' or 'T'")
    if not math.isfinite(float(offset)):
        raise ValueError("effect time offset must be finite")
    value = _metadata_effects(clip).get(name, DEFAULTS[name])
    if not hasattr(value, "get") or "keys" not in value:
        return _number(float(value))
    track = _track_from_metadata(name, value)
    samples = _sample_track(track)
    if not samples:
        return _number(DEFAULTS[name])
    if len(samples) == 1:
        return _number(samples[0][1])

    expression = _number(samples[-1][1])
    for (left_time, left_value), (right_time, right_value) in reversed(
        list(zip(samples, samples[1:]))
    ):
        duration = right_time - left_time
        if duration <= 0:
            continue
        shifted_left = left_time + offset
        shifted_right = right_time + offset
        interpolated = (
            f"({_number(left_value)}+({_number(right_value-left_value)})"
            f"*(({time_variable}-{_number(shifted_left)})/{_number(duration)}))"
        )
        expression = (
            f"if(lt({time_variable},{_number(shifted_right)}),"
            f"{interpolated},{expression})"
        )
    first_time, first_value = samples[0]
    return (
        f"if(lt({time_variable},{_number(first_time+offset)}),"
        f"{_number(first_value)},{expression})"
    )


def evaluate_effects(clip, t: float) -> dict[str, float]:
    """Evaluate all effect values at clip-local time t, with defaults filled in."""
    if not math.isfinite(float(t)):
        raise ValueError("effect evaluation time must be finite")
    out = dict(DEFAULTS)
    for name, value in _metadata_effects(clip).items():
        if name not in DEFAULTS:
            raise ValueError(f"unknown effect: {name}")
        if hasattr(value, "get") and "keys" in value:
            track = _track_from_metadata(name, value)
            if track.keys:
                out[name] = track.value_at(float(t))
        else:
            out[name] = float(value)
    for name, value in out.items():
        if not math.isfinite(value):
            raise ValueError(f"{name} must be finite")
        if name in RANGES and not RANGES[name][0] <= value <= RANGES[name][1]:
            low, high = RANGES[name]
            raise ValueError(f"{name} must be between {low} and {high}")
    if out["scale"] <= 0:
        raise ValueError("scale must be > 0")
    out["opacity"] = min(1.0, max(0.0, out["opacity"]))
    return out
