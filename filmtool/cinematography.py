"""Deterministic camera, optics and shot-planning primitives.

This module plans and validates camera setups; it does not render 3D scenes or
simulate sensor/film response. Unknown physical specifications remain unknown.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

_DATA = Path(__file__).resolve().parent / "data" / "camera_heritage_catalog.json"
_LOOKS: dict[str, dict[str, Any]] = {
    "cinema_verite": {"camera_motion": "handheld", "framing": "observational", "stabilization": "low", "texture": "restrained"},
    "handheld_documentary": {"camera_motion": "handheld", "framing": "responsive", "stabilization": "low", "texture": "natural"},
    "classic_35mm_film": {"camera_motion": "motivated", "framing": "classical", "texture": "35mm_film_emulation"},
    "16mm_documentary": {"camera_motion": "handheld", "framing": "observational", "texture": "16mm_film_emulation"},
    "large_format_cinema": {"camera_motion": "controlled", "framing": "spacious", "depth_of_field": "shallow_when_optically_valid"},
    "anamorphic_cinema": {"lens_family": "anamorphic_prime", "framing": "wide", "texture": "anamorphic_emulation"},
    "broadcast_eng": {"camera_motion": "operator_follow", "framing": "readable", "focus": "deep"},
    "high_speed_photography": {"camera_motion": "locked_or_controlled", "capture_rate": "model_dependent"},
    "natural_light_documentary": {"lighting": "available_light", "framing": "observational"},
    "shallow_depth_portrait": {"framing": "portrait", "depth_of_field": "shallow_when_optically_valid"},
    "coastal_verite_bloom": {
        "camera_motion": "natural_handheld", "framing": "off_center_rule_of_thirds",
        "negative_space": "environmental", "bloom": "restrained_highlight_bloom",
        "depth_of_field": "shallow_when_optically_valid", "color": "naturalistic",
        "texture": "restrained_film_grain",
        "description": "Cinema-verite coastal documentary treatment with candid framing."
    },
}


def _positive(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a finite positive number")
    return float(value)


class CameraCatalog:
    """Validated, offline camera heritage and accessory catalog."""

    def __init__(self, data: Mapping[str, Any] | None = None, path: str | Path | None = None):
        source = Path(path) if path is not None else _DATA
        self.data = dict(data) if data is not None else json.loads(source.read_text(encoding="utf-8"))
        self.validate()

    def validate(self) -> None:
        d = self.data
        if d.get("schema_version") != 1 or not isinstance(d.get("cameras"), list):
            raise ValueError("unsupported camera catalog schema")
        ids = [c.get("id") for c in d["cameras"] if isinstance(c, dict)]
        if len(ids) != len(d["cameras"]) or any(not x for x in ids) or len(ids) != len(set(ids)):
            raise ValueError("camera IDs must be present and unique")
        for camera in d["cameras"]:
            if not camera.get("name") or not camera.get("manufacturer") or not camera.get("spec_status"):
                raise ValueError("camera identity and specification status are required")
            if camera.get("sensor_width_mm") is not None:
                _positive("sensor_width_mm", camera["sensor_width_mm"])
                _positive("sensor_height_mm", camera.get("sensor_height_mm"))
        formats = d.get("sensor_formats", {})
        for camera in d["cameras"]:
            fmt = camera.get("sensor_format")
            if camera.get("sensor_width_mm") is None and fmt not in formats:
                # Model-dependent and historical formats may intentionally have no gate.
                if fmt not in ("model_dependent",):
                    raise ValueError(f"unknown sensor format for {camera['id']}: {fmt}")
        for collection in ("sources", "lens_profiles", "filters", "accessories", "periods"):
            if not isinstance(d.get(collection, []), list):
                raise ValueError(f"{collection} must be a list")
        # The upstream catalog intentionally models look_profiles as a keyed
        # mapping so preset identity is stable and direct lookup is O(1).
        if not isinstance(d.get("look_profiles", {}), dict):
            raise ValueError("look_profiles must be a mapping")

    def cameras(self, *, medium: str | None = None, use: str | None = None, year: int | None = None) -> list[dict[str, Any]]:
        out = []
        for camera in self.data["cameras"]:
            if medium and camera.get("medium", "").lower() != medium.lower():
                continue
            if use and use.lower() not in [x.lower() for x in camera.get("use", [])]:
                continue
            if year is not None and not camera["era_start"] <= year <= camera["era_end"]:
                continue
            out.append(dict(camera))
        return out

    def get(self, camera_id: str) -> dict[str, Any]:
        for camera in self.data["cameras"]:
            if camera["id"] == camera_id:
                return dict(camera)
        raise KeyError(f"unknown camera: {camera_id}")

    def period(self, year: int) -> dict[str, Any]:
        if isinstance(year, bool) or not isinstance(year, int) or not 1890 <= year <= 2100:
            raise ValueError("year must be an integer between 1890 and 2100")
        periods = [p for p in self.data["periods"] if p["start"] <= year <= p["end"]]
        ids = list(dict.fromkeys(cid for p in periods for cid in p["camera_ids"]))
        return {"year": year, "periods": periods, "cameras": [self.get(cid) for cid in ids],
                "warning": "Curated shortlist, not exhaustive; verify exact model release and availability."}


def field_of_view(focal_length_mm: float, sensor_width_mm: float, sensor_height_mm: float,
                  squeeze: float = 1.0) -> dict[str, float]:
    f = _positive("focal_length_mm", focal_length_mm)
    w = _positive("sensor_width_mm", sensor_width_mm)
    h = _positive("sensor_height_mm", sensor_height_mm)
    s = _positive("squeeze", squeeze)
    return {
        "horizontal_degrees": math.degrees(2 * math.atan((w * s) / (2 * f))),
        "vertical_degrees": math.degrees(2 * math.atan(h / (2 * f))),
        "diagonal_degrees": math.degrees(2 * math.atan(math.hypot(w * s, h) / (2 * f))),
    }


def camera_fov(camera_id: str, focal_length_mm: float, catalog: CameraCatalog | None = None,
               squeeze: float = 1.0) -> dict[str, Any]:
    cat = catalog or CameraCatalog()
    camera = cat.get(camera_id)
    width, height = camera.get("sensor_width_mm"), camera.get("sensor_height_mm")
    fmt = cat.data.get("sensor_formats", {}).get(camera.get("sensor_format"), {})
    if width is None or height is None:
        if not fmt:
            raise ValueError(f"sensor dimensions are unknown for {camera_id}; FOV cannot be calculated")
        width, height = fmt["width_mm"], fmt["height_mm"]
    result = field_of_view(focal_length_mm, width, height, squeeze)
    result["assumption"] = fmt.get("kind", "camera-specific dimensions")
    result["camera_id"] = camera_id
    return result


def hyperfocal_distance(focal_length_mm: float, f_number: float, coc_mm: float) -> float:
    f = _positive("focal_length_mm", focal_length_mm)
    n = _positive("f_number", f_number)
    c = _positive("coc_mm", coc_mm)
    return (f * f) / (n * c) + f


def depth_of_field(focal_length_mm: float, f_number: float, focus_distance_mm: float,
                   coc_mm: float) -> dict[str, float | None]:
    f = _positive("focal_length_mm", focal_length_mm)
    n = _positive("f_number", f_number)
    s = _positive("focus_distance_mm", focus_distance_mm)
    c = _positive("coc_mm", coc_mm)
    if s <= f:
        raise ValueError("focus distance must exceed focal length")
    h = hyperfocal_distance(f, n, c)
    near = (h * s) / (h + (s - f))
    denom = h - (s - f)
    far = None if denom <= 0 else (h * s) / denom
    return {"near_mm": near, "far_mm": far, "total_mm": None if far is None else far - near,
            "hyperfocal_mm": h}


def nd_exposure_factor(stops: float) -> float:
    if isinstance(stops, bool) or not isinstance(stops, (int, float)) or not math.isfinite(stops) or stops < 0:
        raise ValueError("ND stops must be finite and non-negative")
    return 2.0 ** float(stops)


def build_rig(camera_id: str, lens_mount: str, *, lens_profile: str | None = None,
              accessories: Sequence[str] = (), filters: Sequence[str] = (),
              catalog: CameraCatalog | None = None) -> dict[str, Any]:
    cat = catalog or CameraCatalog()
    camera = cat.get(camera_id)
    if lens_mount not in camera.get("mounts", []):
        raise ValueError(f"catalog mount mismatch: {lens_mount!r} is not listed for {camera_id}")
    lenses = [x for x in cat.data["lens_profiles"] if lens_mount in x.get("mounts", [])
              and (lens_profile is None or x["id"] == lens_profile)]
    if not lenses:
        raise ValueError(f"no catalog lens profile for mount {lens_mount!r}")
    amap = {x["id"]: x for x in cat.data["accessories"]}
    fmap = {x["id"]: x for x in cat.data["filters"]}
    unknown_a, unknown_f = sorted(set(accessories) - amap.keys()), sorted(set(filters) - fmap.keys())
    if unknown_a or unknown_f:
        raise ValueError(f"unknown rig components: accessories={unknown_a}, filters={unknown_f}")
    return {"camera": camera, "mount": lens_mount, "compatible_lens_profiles": lenses,
            "accessories": [amap[x] for x in accessories], "filters": [fmap[x] for x in filters],
            "physical_fit": "NOT_VERIFIED: catalog compatibility only; check exact SKU, flange depth, image circle, clearance, power and payload."}


def _normalize_quaternion(q: Sequence[float]) -> tuple[float, float, float, float]:
    if len(q) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in q):
        raise ValueError("quaternion must contain four finite numbers")
    norm = math.sqrt(sum(float(v) ** 2 for v in q))
    if norm <= 1e-12:
        raise ValueError("quaternion must be non-zero")
    return tuple(float(v) / norm for v in q)


@dataclass(frozen=True)
class CameraPose:
    position: tuple[float, float, float]
    orientation: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 0.0)

    def __post_init__(self):
        if len(self.position) != 3 or any(not math.isfinite(float(v)) for v in self.position):
            raise ValueError("position must contain three finite values")
        object.__setattr__(self, "orientation", _normalize_quaternion(self.orientation))


def _slerp(a: Sequence[float], b: Sequence[float], t: float) -> tuple[float, float, float, float]:
    dot = sum(x * y for x, y in zip(a, b))
    if dot < 0:
        b = tuple(-x for x in b)
        dot = -dot
    dot = max(-1.0, min(1.0, dot))
    if dot > 0.9995:
        return _normalize_quaternion(tuple(x + t * (y - x) for x, y in zip(a, b)))
    theta = math.acos(dot)
    scale = math.sin(theta)
    wa, wb = math.sin((1 - t) * theta) / scale, math.sin(t * theta) / scale
    return _normalize_quaternion(tuple(wa * x + wb * y for x, y in zip(a, b)))


@dataclass(frozen=True)
class CameraPath:
    """Deterministic piecewise pose path with linear position and shortest-arc SLERP."""

    keyframes: tuple[tuple[float, CameraPose], ...]

    def __post_init__(self):
        if len(self.keyframes) < 2:
            raise ValueError("camera path requires at least two keyframes")
        times = [float(k[0]) for k in self.keyframes]
        if any(not math.isfinite(t) or t < 0 for t in times) or times != sorted(set(times)):
            raise ValueError("keyframe times must be finite, non-negative and strictly increasing")
        if any(not isinstance(p, CameraPose) for _, p in self.keyframes):
            raise ValueError("every keyframe must contain a CameraPose")

    def sample(self, time_seconds: float) -> CameraPose:
        t = float(time_seconds)
        if not math.isfinite(t):
            raise ValueError("sample time must be finite")
        if t <= self.keyframes[0][0]:
            return self.keyframes[0][1]
        if t >= self.keyframes[-1][0]:
            return self.keyframes[-1][1]
        for (ta, a), (tb, b) in zip(self.keyframes, self.keyframes[1:]):
            if ta <= t <= tb:
                u = (t - ta) / (tb - ta)
                pos = tuple(x + (y - x) * u for x, y in zip(a.position, b.position))
                return CameraPose(pos, _slerp(a.orientation, b.orientation, u))
        raise RuntimeError("unreachable camera path interval")


def plan_shot(shot_type: str, *, subject: str, framing: str | None = None,
              movement: str = "locked", composition: Mapping[str, Any] | None = None,
              duration_seconds: float = 4.0) -> dict[str, Any]:
    if not isinstance(shot_type, str) or not shot_type.strip() or not isinstance(subject, str) or not subject.strip():
        raise ValueError("shot_type and subject are required")
    duration = _positive("duration_seconds", duration_seconds)
    supported = {"establishing", "wide", "medium", "close_up", "extreme_close_up",
                 "over_the_shoulder", "pov", "tracking", "crane", "aerial",
                 "documentary", "action", "environmental"}
    if shot_type not in supported:
        raise ValueError(f"unsupported shot type: {shot_type}")
    allowed_moves = {"locked", "dolly", "track", "pan", "tilt", "crane", "jib",
                     "orbit", "arc", "handheld", "stabilized", "follow"}
    if movement not in allowed_moves:
        raise ValueError(f"unsupported camera movement: {movement}")
    comp = dict(composition or {})
    unknown = set(comp) - {"rule_of_thirds", "negative_space", "headroom", "lead_room",
                           "eyeline", "screen_direction", "action_axis"}
    if unknown:
        raise ValueError(f"unknown composition constraints: {sorted(unknown)}")
    return {"shot_type": shot_type, "subject": subject, "framing": framing or shot_type,
            "movement": movement, "duration_seconds": duration, "composition": comp,
            "composition_guide": composition_guide(
                rule_of_thirds=bool(comp.get("rule_of_thirds", True)),
                negative_space=comp.get("negative_space") if isinstance(comp.get("negative_space"), str) else None,
                headroom=comp.get("headroom") if isinstance(comp.get("headroom"), (int, float)) else None,
                lead_room=comp.get("lead_room") if isinstance(comp.get("lead_room"), str) else None,
            ),
            "capability": "SHOT_PLAN_ONLY: no scene geometry, visibility query or renderer was executed."}


def get_look_preset(name: str, overrides: Mapping[str, Any] | None = None) -> dict[str, Any]:
    key = name.lower()
    aliases = {"coastal_verite_bloom": "coastal_verite_bloom"}
    if key not in _LOOKS:
        raise KeyError(f"unknown look preset: {name}")
    preset = dict(_LOOKS[key])
    for k, v in dict(overrides or {}).items():
        if k not in preset:
            raise ValueError(f"cannot override undeclared preset field: {k}")
        preset[k] = v
    return {"id": key, "version": "1.0.0", "parameters": preset,
            "execution": "DESCRIPTIVE_PRESET_ONLY: no physical camera emulation or render is implied."}


def set_project_camera_setup(project: Any, setup: Mapping[str, Any]) -> None:
    """Persist camera setup in existing project metadata; caller invokes project.save()."""
    if not isinstance(setup, Mapping):
        raise ValueError("camera setup must be a mapping")
    encoded = json.dumps(dict(setup), sort_keys=True, allow_nan=False)
    project.metadata["camera_setup"] = json.loads(encoded)


# ---------------------------------------------------------------------------
# Virtual camera projection and coordinate transforms
# ---------------------------------------------------------------------------

def _finite_vector(name: str, values: Sequence[float], length: int) -> tuple[float, ...]:
    if len(values) != length or any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
        for v in values
    ):
        raise ValueError(f"{name} must contain {length} finite numbers")
    return tuple(float(v) for v in values)


def _quat_conjugate(q: Sequence[float]) -> tuple[float, float, float, float]:
    w, x, y, z = _normalize_quaternion(q)
    return (w, -x, -y, -z)


def _quat_multiply(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float, float]:
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (
        aw*bw - ax*bx - ay*by - az*bz,
        aw*bx + ax*bw + ay*bz - az*by,
        aw*by - ax*bz + ay*bw + az*bx,
        aw*bz + ax*by - ay*bx + az*bw,
    )


def _rotate_vector(q: Sequence[float], v: Sequence[float]) -> tuple[float, float, float]:
    qn = _normalize_quaternion(q)
    p = (0.0, float(v[0]), float(v[1]), float(v[2]))
    result = _quat_multiply(_quat_multiply(qn, p), _quat_conjugate(qn))
    return (result[1], result[2], result[3])


@dataclass(frozen=True)
class CameraModel:
    """Camera intrinsics and clipping planes. Local camera forward is negative Z."""

    sensor_width_mm: float
    sensor_height_mm: float
    focal_length_mm: float
    near: float = 0.1
    far: float = 10000.0
    projection: str = "perspective"
    orthographic_height: float | None = None
    squeeze: float = 1.0

    def __post_init__(self):
        for name in ("sensor_width_mm", "sensor_height_mm", "focal_length_mm", "near", "far", "squeeze"):
            _positive(name, getattr(self, name))
        if self.far <= self.near:
            raise ValueError("far clipping plane must be greater than near")
        if self.projection not in ("perspective", "orthographic"):
            raise ValueError("projection must be perspective or orthographic")
        if self.projection == "orthographic":
            _positive("orthographic_height", self.orthographic_height)


def camera_space_point(pose: CameraPose, world_point: Sequence[float]) -> tuple[float, float, float]:
    """Transform a world point into camera coordinates (+X right, +Y up, -Z forward)."""
    point = _finite_vector("world_point", world_point, 3)
    delta = tuple(point[i] - pose.position[i] for i in range(3))
    return _rotate_vector(_quat_conjugate(pose.orientation), delta)


def view_matrix(pose: CameraPose) -> tuple[tuple[float, ...], ...]:
    """Return a row-major 4x4 world-to-camera matrix."""
    r = _rotate_vector(_quat_conjugate(pose.orientation), (1.0, 0.0, 0.0))
    u = _rotate_vector(_quat_conjugate(pose.orientation), (0.0, 1.0, 0.0))
    b = _rotate_vector(_quat_conjugate(pose.orientation), (0.0, 0.0, 1.0))
    x, y, z = pose.position
    return (
        (r[0], r[1], r[2], -sum(r[i] * (x, y, z)[i] for i in range(3))),
        (u[0], u[1], u[2], -sum(u[i] * (x, y, z)[i] for i in range(3))),
        (b[0], b[1], b[2], -sum(b[i] * (x, y, z)[i] for i in range(3))),
        (0.0, 0.0, 0.0, 1.0),
    )


def projection_matrix(camera: CameraModel, aspect_ratio: float | None = None) -> tuple[tuple[float, ...], ...]:
    """Return an OpenGL-style row-major projection matrix (NDC Z in [-1, 1])."""
    aspect = _positive("aspect_ratio", aspect_ratio if aspect_ratio is not None
                       else camera.sensor_width_mm / camera.sensor_height_mm)
    n, f = camera.near, camera.far
    if camera.projection == "perspective":
        # Sensor/focal geometry determines vertical FOV; anamorphic squeeze
        # changes horizontal coverage, not vertical coverage.
        fy = camera.focal_length_mm / (camera.sensor_height_mm / 2.0)
        fx = fy / aspect
        fx /= camera.squeeze
        return (
            (fx, 0.0, 0.0, 0.0),
            (0.0, fy, 0.0, 0.0),
            (0.0, 0.0, -(f+n)/(f-n), -(2*f*n)/(f-n)),
            (0.0, 0.0, -1.0, 0.0),
        )
    height = _positive("orthographic_height", camera.orthographic_height)
    width = height * aspect
    return (
        (2.0/width, 0.0, 0.0, 0.0),
        (0.0, 2.0/height, 0.0, 0.0),
        (0.0, 0.0, -2.0/(f-n), -(f+n)/(f-n)),
        (0.0, 0.0, 0.0, 1.0),
    )


def project_point(camera: CameraModel, pose: CameraPose, world_point: Sequence[float],
                  aspect_ratio: float | None = None) -> dict[str, float | bool]:
    """Project a world point into normalized image coordinates and NDC depth."""
    x, y, z = camera_space_point(pose, world_point)
    depth = -z
    if depth < camera.near or depth > camera.far:
        return {"visible_in_frustum": False, "depth": depth}
    aspect = _positive("aspect_ratio", aspect_ratio if aspect_ratio is not None
                       else camera.sensor_width_mm / camera.sensor_height_mm)
    if camera.projection == "perspective":
        half_h = camera.sensor_height_mm / 2.0
        half_w = (camera.sensor_height_mm / 2.0) * aspect * camera.squeeze
        nx = (x * camera.focal_length_mm / depth) / half_w
        ny = (y * camera.focal_length_mm / depth) / half_h
    else:
        height = _positive("orthographic_height", camera.orthographic_height)
        nx, ny = x / (height * aspect / 2.0), y / (height / 2.0)
    visible = -1.0 <= nx <= 1.0 and -1.0 <= ny <= 1.0
    return {"visible_in_frustum": visible, "x_ndc": nx, "y_ndc": ny,
            "depth": depth, "u": (nx + 1.0) / 2.0, "v": (1.0 - ny) / 2.0}


def look_at_pose(position: Sequence[float], target: Sequence[float],
                 up: Sequence[float] = (0.0, 1.0, 0.0)) -> CameraPose:
    """Construct a camera pose looking from position to target (-Z forward)."""
    p = _finite_vector("position", position, 3)
    target_v = _finite_vector("target", target, 3)
    up_v = _finite_vector("up", up, 3)
    forward = tuple(target_v[i] - p[i] for i in range(3))
    length = math.sqrt(sum(v*v for v in forward))
    if length <= 1e-12:
        raise ValueError("camera position and target must differ")
    forward = tuple(v / length for v in forward)
    right = (forward[1]*up_v[2] - forward[2]*up_v[1],
             forward[2]*up_v[0] - forward[0]*up_v[2],
             forward[0]*up_v[1] - forward[1]*up_v[0])
    rlen = math.sqrt(sum(v*v for v in right))
    if rlen <= 1e-12:
        raise ValueError("up vector must not be parallel to viewing direction")
    right = tuple(v/rlen for v in right)
    true_up = (right[1]*forward[2] - right[2]*forward[1],
               right[2]*forward[0] - right[0]*forward[2],
               right[0]*forward[1] - right[1]*forward[0])
    # Rotation matrix columns are camera right, up and backward.
    backward = tuple(-v for v in forward)
    m00, m01, m02 = right[0], true_up[0], backward[0]
    m10, m11, m12 = right[1], true_up[1], backward[1]
    m20, m21, m22 = right[2], true_up[2], backward[2]
    trace = m00 + m11 + m22
    if trace > 0:
        s = math.sqrt(trace + 1.0) * 2
        q = (0.25*s, (m21-m12)/s, (m02-m20)/s, (m10-m01)/s)
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0+m00-m11-m22)*2
        q = ((m21-m12)/s, 0.25*s, (m01+m10)/s, (m02+m20)/s)
    elif m11 > m22:
        s = math.sqrt(1.0+m11-m00-m22)*2
        q = ((m02-m20)/s, (m01+m10)/s, 0.25*s, (m12+m21)/s)
    else:
        s = math.sqrt(1.0+m22-m00-m11)*2
        q = ((m10-m01)/s, (m02+m20)/s, (m12+m21)/s, 0.25*s)
    return CameraPose(p, _normalize_quaternion(q))


def deterministic_handheld_pose(base: CameraPose, time_seconds: float, *,
                                seed: int = 0, translation_amplitude: float = 0.015,
                                rotation_amplitude_degrees: float = 0.35,
                                frequency_hz: float = 8.0) -> CameraPose:
    """Small deterministic procedural shake; same inputs always yield same pose."""
    import random
    t = _finite_vector("time_seconds", (time_seconds,), 1)[0]
    if t < 0:
        raise ValueError("time_seconds must be non-negative")
    trans = _positive("translation_amplitude", translation_amplitude)
    rot = _positive("rotation_amplitude_degrees", rotation_amplitude_degrees)
    freq = _positive("frequency_hz", frequency_hz)
    frame = int(round(t * freq))
    rng = random.Random((int(seed) << 32) ^ frame)
    offset = tuple(rng.uniform(-trans, trans) for _ in range(3))
    angles = [math.radians(rng.uniform(-rot, rot)) for _ in range(3)]
    # Small-angle quaternion composed around local X/Y/Z.
    def axis_q(axis: int, angle: float):
        v = [0.0, 0.0, 0.0]
        v[axis] = math.sin(angle / 2.0)
        return (math.cos(angle / 2.0), *v)
    shake_q = _quat_multiply(_quat_multiply(axis_q(1, angles[1]), axis_q(0, angles[0])), axis_q(2, angles[2]))
    position = tuple(base.position[i] + offset[i] for i in range(3))
    orientation = _normalize_quaternion(_quat_multiply(base.orientation, shake_q))
    return CameraPose(position, orientation)


def _json_compatible(value: Any) -> Any:
    """Convert OTIO's mapping wrappers and tuples into strict JSON values."""
    if isinstance(value, Mapping):
        return {str(key): _json_compatible(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_compatible(item) for item in value]
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    raise ValueError(f"camera metadata contains a non-JSON value: {type(value).__name__}")


def attach_clip_camera_setup(clip: Any, setup: Mapping[str, Any]) -> None:
    """Store JSON-safe camera metadata on an OTIO clip without changing timing."""
    encoded = _json_compatible(setup)
    filmtool = _json_compatible(clip.metadata.get("filmtool", {}))
    filmtool["camera_setup"] = encoded
    clip.metadata["filmtool"] = filmtool


def read_clip_camera_setup(clip: Any) -> dict[str, Any] | None:
    """Return a detached camera setup from an OTIO clip, if present."""
    value = clip.metadata.get("filmtool", {}).get("camera_setup")
    return None if value is None else _json_compatible(value)


def dolly_pose(pose: CameraPose, distance: float) -> CameraPose:
    """Translate along camera-local forward; positive distance moves forward."""
    amount = _finite_vector("distance", (distance,), 1)[0]
    forward = _rotate_vector(pose.orientation, (0.0, 0.0, -1.0))
    position = tuple(pose.position[i] + forward[i] * amount for i in range(3))
    return CameraPose(position, pose.orientation)


def orbit_pose(target: Sequence[float], radius: float, azimuth_degrees: float,
               elevation_degrees: float = 0.0) -> CameraPose:
    """Place a camera on a deterministic spherical orbit and aim it at target."""
    target_v = _finite_vector("target", target, 3)
    r = _positive("radius", radius)
    az = math.radians(_finite_vector("azimuth_degrees", (azimuth_degrees,), 1)[0])
    el = math.radians(_finite_vector("elevation_degrees", (elevation_degrees,), 1)[0])
    if not -89.9 <= math.degrees(el) <= 89.9:
        raise ValueError("elevation must be between -89.9 and 89.9 degrees")
    offset = (r * math.cos(el) * math.sin(az),
              r * math.sin(el),
              r * math.cos(el) * math.cos(az))
    position = tuple(target_v[i] + offset[i] for i in range(3))
    return look_at_pose(position, target_v)


def camera_plan_stage_result(shot_plan: Mapping[str, Any]):
    """Wrap a declarative camera plan in Filmtool's structured StageResult."""
    from .stage import StageResult
    payload = json.loads(json.dumps(dict(shot_plan), sort_keys=True, allow_nan=False))
    return StageResult.procedural(
        "camera-plan", data=payload,
        capability="PLANNING_ONLY",
        renderer_executed=False,
    )


class CameraRendererAdapter:
    """Fail-closed adapter contract for optional real 3D camera renderers.

    Filmtool's current FFmpeg timeline renderer does not implement this contract.
    A backend must explicitly advertise 3D support and evidence before invocation.
    """

    def __init__(self, backend: Any | None = None):
        self.backend = backend

    def capabilities(self) -> dict[str, Any]:
        if self.backend is None:
            return {"available": False, "reason": "no 3D camera renderer is configured"}
        capability_fn = getattr(self.backend, "camera_capabilities", None)
        render_fn = getattr(self.backend, "render_camera_scene", None)
        if not callable(capability_fn) or not callable(render_fn):
            return {"available": False, "reason": "backend does not implement the camera-render contract"}
        try:
            declared = capability_fn()
        except Exception as exc:
            return {"available": False, "reason": f"backend capability probe failed: {exc}"}
        if not isinstance(declared, Mapping):
            return {"available": False, "reason": "backend capability record is not a mapping"}
        evidence = declared.get("evidence")
        if declared.get("supports_3d") is not True or not isinstance(evidence, str) or not evidence.strip():
            return {"available": False, "reason": "backend has not supplied explicit 3D capability evidence"}
        return {"available": True, "backend": declared.get("backend", type(self.backend).__name__),
                "evidence": evidence, "features": list(declared.get("features", []))}

    def render(self, *, scene: Any, camera: CameraModel, pose: CameraPose,
               output_path: str | Path):
        """Invoke a declared backend; never substitute a placeholder render."""
        from .stage import StageResult
        caps = self.capabilities()
        if not caps["available"]:
            return StageResult.skipped("camera-render", reason=caps["reason"])
        output = Path(output_path)
        if output.exists() or output.is_symlink():
            return StageResult.failed("camera-render", error=f"output already exists: {output}")
        try:
            result = self.backend.render_camera_scene(
                scene=scene, camera=camera, pose=pose, output_path=output
            )
        except Exception as exc:
            return StageResult.failed("camera-render", error=str(exc))
        if not isinstance(result, StageResult):
            return StageResult.failed("camera-render", error="backend did not return a Filmtool StageResult")
        if not result.ok:
            return result
        if not output.is_file() or output.stat().st_size <= 0:
            return StageResult.failed("camera-render", error="backend reported success without a non-empty output file")
        result.metadata.setdefault("camera_backend", caps["backend"])
        result.metadata.setdefault("capability_evidence", caps["evidence"])
        return result


def translate_camera(pose: CameraPose, *, right: float = 0.0, up: float = 0.0,
                     forward: float = 0.0) -> CameraPose:
    """Truck/pedestal/dolly in camera-local axes."""
    offsets = _finite_vector("camera translation", (right, up, forward), 3)
    axes = (
        _rotate_vector(pose.orientation, (1.0, 0.0, 0.0)),
        _rotate_vector(pose.orientation, (0.0, 1.0, 0.0)),
        _rotate_vector(pose.orientation, (0.0, 0.0, -1.0)),
    )
    position = tuple(pose.position[i] + sum(offsets[j] * axes[j][i] for j in range(3))
                     for i in range(3))
    return CameraPose(position, pose.orientation)


def pan_tilt_roll(pose: CameraPose, *, pan_degrees: float = 0.0,
                  tilt_degrees: float = 0.0, roll_degrees: float = 0.0) -> CameraPose:
    """Apply local yaw, pitch and roll in a stable, documented order."""
    pan, tilt, roll = [math.radians(v) for v in _finite_vector(
        "pan_tilt_roll", (pan_degrees, tilt_degrees, roll_degrees), 3)]
    def axis_q(axis: int, angle: float):
        values = [0.0, 0.0, 0.0]
        values[axis] = math.sin(angle / 2.0)
        return (math.cos(angle / 2.0), *values)
    rotation = _quat_multiply(
        _quat_multiply(axis_q(1, pan), axis_q(0, tilt)), axis_q(2, roll)
    )
    return CameraPose(pose.position, _normalize_quaternion(
        _quat_multiply(pose.orientation, rotation)
    ))


def composition_guide(*, rule_of_thirds: bool = True,
                      negative_space: str | None = None,
                      subject_side: str | None = None,
                      vertical_anchor: str = "center",
                      headroom: float | None = None,
                      lead_room: str | None = None) -> dict[str, Any]:
    """Return normalized framing guidance; does not inspect or render a scene."""
    if negative_space not in (None, "left", "right", "top", "bottom"):
        raise ValueError("negative_space must be left, right, top, bottom or None")
    if subject_side not in (None, "left", "center", "right"):
        raise ValueError("subject_side must be left, center or right")
    if vertical_anchor not in ("upper", "center", "lower"):
        raise ValueError("vertical_anchor must be upper, center or lower")
    if lead_room not in (None, "left", "right"):
        raise ValueError("lead_room must be left, right or None")
    if headroom is not None and (
        isinstance(headroom, bool) or not isinstance(headroom, (int, float))
        or not math.isfinite(headroom) or not 0 <= headroom <= 0.5
    ):
        raise ValueError("headroom must be between 0 and 0.5 of image height")
    if subject_side is None:
        subject_side = "right" if negative_space == "left" else "left" if negative_space == "right" else "center"
    x = {"left": 1/3, "center": 0.5, "right": 2/3}[subject_side] if rule_of_thirds else {"left": 0.25, "center": 0.5, "right": 0.75}[subject_side]
    y = {"upper": 1/3, "center": 0.5, "lower": 2/3}[vertical_anchor] if rule_of_thirds else {"upper": 0.25, "center": 0.5, "lower": 0.75}[vertical_anchor]
    return {
        "subject_anchor": {"u": x, "v": y},
        "negative_space": negative_space,
        "headroom_fraction": headroom,
        "lead_room": lead_room,
        "interpretation": "normalized framing recommendation only; subject bounds and scene visibility were not measured",
    }
