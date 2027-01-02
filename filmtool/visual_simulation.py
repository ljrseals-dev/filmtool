"""Deterministic visual digital-twin scene model for autonomous-system demos.

Produces renderer-neutral scene state and animation samples. It does not
connect to hardware, render pixels, or authorize physical actions.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Mapping, Sequence


CAMERA_PRESETS = (
    "establishing", "three_quarter_product", "orthographic", "macro",
    "top_down", "cutaway", "exploded", "orbit", "tracking", "interface",
)
SCENARIOS = (
    "normal_operation", "environmental_warning", "sensor_failure",
    "offline_operation", "mechanical_access", "unauthorized_action",
)


@dataclass(frozen=True)
class CameraPreset:
    name: str
    projection: str
    framing: str
    movement: str


CAMERAS = {
    "establishing": CameraPreset("establishing", "perspective", "wide scene", "slow dolly in"),
    "three_quarter_product": CameraPreset("three_quarter_product", "perspective", "three-quarter product", "locked"),
    "orthographic": CameraPreset("orthographic", "orthographic", "technical elevation", "locked"),
    "macro": CameraPreset("macro", "perspective", "sensor/detail close-up", "slow push"),
    "top_down": CameraPreset("top_down", "orthographic", "top-down plan", "locked"),
    "cutaway": CameraPreset("cutaway", "orthographic", "section cutaway", "locked"),
    "exploded": CameraPreset("exploded", "orthographic", "exploded assembly", "radial reveal"),
    "orbit": CameraPreset("orbit", "perspective", "three-quarter orbit", "orbit"),
    "tracking": CameraPreset("tracking", "perspective", "moving subject", "tracking"),
    "interface": CameraPreset("interface", "orthographic", "device display", "locked"),
}


@dataclass(frozen=True)
class MaterialSpec:
    name: str
    base_color: str
    metallic: float
    roughness: float
    emission: float = 0.0


MATERIALS = {
    "housing": MaterialSpec("housing", "#263746", 0.72, 0.34),
    "carousel": MaterialSpec("carousel", "#87939b", 0.82, 0.28),
    "window": MaterialSpec("window", "#8fc9d8", 0.12, 0.16, 0.08),
    "indicator": MaterialSpec("indicator", "#55d68b", 0.0, 0.3, 1.0),
    "warning": MaterialSpec("warning", "#ffad42", 0.0, 0.32, 1.0),
}


def _finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def scenario_events(name: str) -> list[dict[str, Any]]:
    """Return a deterministic, illustrative timeline for a named scenario."""
    if name not in SCENARIOS:
        raise ValueError("unknown simulation scenario")
    base = "2027-01-02T08:"
    events: dict[str, list[dict[str, Any]]] = {
        "normal_operation": [
            {"time": 0.0, "kind": "reminder", "status": "acknowledged", "label": "Reminder acknowledged"},
            {"time": 2.0, "kind": "sensor", "status": "normal", "label": "Environment within demo thresholds"},
            {"time": 4.0, "kind": "access", "status": "closed", "label": "Enclosure closed"},
        ],
        "environmental_warning": [
            {"time": 0.0, "kind": "sensor", "status": "normal", "label": "Baseline observation"},
            {"time": 2.0, "kind": "sensor", "status": "warning", "label": "Temperature threshold exceeded"},
        ],
        "sensor_failure": [
            {"time": 0.0, "kind": "sensor", "status": "normal", "label": "Sensor connected"},
            {"time": 2.0, "kind": "sensor", "status": "fault", "label": "Sensor reading unavailable"},
        ],
        "offline_operation": [
            {"time": 0.0, "kind": "network", "status": "normal", "label": "Local simulation active"},
            {"time": 2.0, "kind": "network", "status": "offline", "label": "Network unavailable; local state retained"},
        ],
        "mechanical_access": [
            {"time": 0.0, "kind": "access", "status": "closed", "label": "Enclosure closed"},
            {"time": 2.0, "kind": "access", "status": "open", "label": "Access event recorded"},
            {"time": 4.0, "kind": "access", "status": "closed", "label": "Closure reported"},
        ],
        "unauthorized_action": [
            {"time": 0.0, "kind": "authorization", "status": "denied", "label": "Unauthorized action denied"},
        ],
    }
    return [dict(item) for item in events[name]]


def build_visual_scene(
    scenario: str = "normal_operation",
    camera: str = "three_quarter_product",
    duration: float = 6.0,
) -> dict[str, Any]:
    """Build a renderer-neutral scene manifest with deterministic animation."""
    duration = _finite(duration, "duration")
    if duration <= 0 or duration > 3600:
        raise ValueError("duration must be greater than zero and at most 3600 seconds")
    if camera not in CAMERAS:
        raise ValueError("unsupported camera preset")
    events = scenario_events(scenario)
    end = max(duration, max(item["time"] for item in events))
    return {
        "schema_version": "1.0",
        "simulation_only": True,
        "hardware_connected": False,
        "physical_actions_authorized": False,
        "scenario": scenario,
        "duration_seconds": end,
        "camera": asdict(CAMERAS[camera]),
        "materials": {key: asdict(value) for key, value in MATERIALS.items()},
        "objects": [
            {"id": "device_housing", "shape": "rounded_enclosure", "material": "housing"},
            {"id": "carousel", "shape": "radial_compartment_disc", "material": "carousel"},
            {"id": "inspection_window", "shape": "transparent_panel", "material": "window"},
            {"id": "status_indicator", "shape": "emissive_ring", "material": "indicator"},
            {"id": "display", "shape": "flat_panel", "material": "window"},
        ],
        "events": events,
        "animation_tracks": {
            "carousel_rotation_degrees": [{"time": 0.0, "value": 0.0}, {"time": 2.0, "value": 90.0}, {"time": 4.0, "value": 180.0}],
            "door_open_fraction": [{"time": 0.0, "value": 0.0}, {"time": 1.0, "value": 0.0}, {"time": 2.0, "value": 1.0}, {"time": 4.0, "value": 0.0}],
            "indicator_pulse": [{"time": 0.0, "value": 0.25}, {"time": 0.5, "value": 1.0}, {"time": 1.0, "value": 0.25}],
        },
        "limitations": [
            "Renderer-neutral scene description; no pixels or 3D asset are rendered.",
            "Illustrative geometry and materials do not represent verified hardware dimensions or construction.",
            "Scenario events are synthetic fixtures, not live sensor or access evidence.",
            "No medication inventory, dispensing, dose advice or physical actuation is modeled.",
        ],
    }


def sample_animation(scene: Mapping[str, Any], time_seconds: float) -> dict[str, float]:
    """Linearly sample deterministic tracks at a clamped timeline position."""
    if not isinstance(scene, Mapping) or "animation_tracks" not in scene:
        raise ValueError("scene must contain animation_tracks")
    t = _finite(time_seconds, "time_seconds")
    duration = _finite(scene.get("duration_seconds"), "duration_seconds")
    t = min(max(t, 0.0), duration)
    sampled: dict[str, float] = {}
    for name, keys in scene["animation_tracks"].items():
        if not isinstance(keys, Sequence) or not keys:
            raise ValueError("animation track must contain keyframes")
        ordered = sorted(keys, key=lambda key: key["time"])
        if t <= ordered[0]["time"]:
            sampled[name] = float(ordered[0]["value"])
            continue
        if t >= ordered[-1]["time"]:
            sampled[name] = float(ordered[-1]["value"])
            continue
        for left, right in zip(ordered, ordered[1:]):
            if left["time"] <= t <= right["time"]:
                span = right["time"] - left["time"]
                if span <= 0:
                    raise ValueError("animation keyframe times must increase")
                alpha = (t - left["time"]) / span
                sampled[name] = float(left["value"]) + (float(right["value"]) - float(left["value"])) * alpha
                break
    return sampled


def playback_time(elapsed_seconds: float, speed: float, duration: float, paused: bool = False) -> float:
    """Pure playback clock: deterministic, clamped, and safe for pause/resume."""
    elapsed = _finite(elapsed_seconds, "elapsed_seconds")
    rate = _finite(speed, "speed")
    length = _finite(duration, "duration")
    if elapsed < 0 or length <= 0 or not 0.1 <= rate <= 8.0:
        raise ValueError("invalid playback parameters")
    return min(length, 0.0 if paused else elapsed * rate)
