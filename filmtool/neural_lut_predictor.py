"""Offline-first deterministic cinematic LUT prediction and .cube utilities."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from typing import Iterable, Protocol, Sequence

RGB = tuple[float, float, float]
MAX_LUT_SIZE = 33


def _rgb(value: Sequence[float]) -> RGB:
    if isinstance(value, (str, bytes)) or len(value) != 3:
        raise ValueError("RGB values must contain exactly three channels")
    result = tuple(float(v) for v in value)
    if not all(math.isfinite(v) and 0.0 <= v <= 1.0 for v in result):
        raise ValueError("RGB channels must be finite and between 0 and 1")
    return result  # type: ignore[return-value]


@dataclass(frozen=True)
class FrameAnalysis:
    sample_count: int
    mean_rgb: RGB
    mean_luma: float
    contrast: float
    shadow_fraction: float
    highlight_fraction: float
    clipping_fraction: float


def analyze_frame(pixels: Iterable[Sequence[float]]) -> FrameAnalysis:
    count = 0
    sums = [0.0, 0.0, 0.0]
    luma_sum = luma_sq = 0.0
    shadows = highlights = clipped = 0
    for raw in pixels:
        r, g, b = _rgb(raw)
        y = 0.2126 * r + 0.7152 * g + 0.0722 * b
        count += 1
        for i, channel in enumerate((r, g, b)):
            sums[i] += channel
        luma_sum += y
        luma_sq += y * y
        shadows += y < 0.10
        highlights += y > 0.90
        clipped += max(r, g, b) >= 0.999
    if not count:
        raise ValueError("at least one RGB sample is required")
    mean_y = luma_sum / count
    return FrameAnalysis(count, tuple(v / count for v in sums), mean_y,
                         math.sqrt(max(0.0, luma_sq / count - mean_y ** 2)),
                         shadows / count, highlights / count, clipped / count)


@dataclass(frozen=True)
class Prediction:
    profile: str
    strength: float
    analysis: FrameAnalysis
    inference: str = "deterministic-baseline"
    parameters: tuple[float, float, float, float, float] | None = None


class PredictorAdapter(Protocol):
    def predict(self, analysis: FrameAnalysis, profile: str) -> Sequence[float]: ...


_PROFILES = {
    "hollywood-neutral": (0.015, 0.010, -0.005, 1.04, 1.02),
    "film-noir": (0.0, 0.0, 0.0, 1.28, 0.72),
    "neo-noir": (-0.012, 0.006, 0.025, 1.18, 0.90),
    "thriller": (-0.010, 0.0, 0.018, 1.16, 0.92),
    "drama": (0.018, 0.006, -0.008, 1.02, 0.94),
    "warm-cinematic": (0.035, 0.012, -0.025, 1.05, 0.98),
    "cool-cinematic": (-0.018, 0.004, 0.035, 1.06, 0.96),
    "music-video": (0.008, -0.004, 0.018, 1.14, 1.12),
    "theatrical-contrast": (0.0, 0.0, 0.0, 1.22, 1.0),
    "naturalistic-documentary": (0.0, 0.0, 0.0, 0.98, 0.96),
}


class NeuralLutPredictor:
    """Deterministic baseline predictor; no trained neural model is bundled."""
    profiles = tuple(_PROFILES)

    def __init__(self, adapter: PredictorAdapter | None = None):
        self.adapter = adapter

    def predict(self, pixels: Iterable[Sequence[float]], profile: str,
                strength: float = 1.0) -> Prediction:
        if profile not in _PROFILES:
            raise ValueError(f"unknown profile: {profile}")
        strength = float(strength)
        if not math.isfinite(strength) or not 0 <= strength <= 1:
            raise ValueError("strength must be finite and between 0 and 1")
        analysis = analyze_frame(pixels)
        inference = "deterministic-baseline"
        parameters = None
        if self.adapter is not None:
            # Adapter returns RGB tints followed by contrast and saturation.
            raw = tuple(float(v) for v in self.adapter.predict(analysis, profile))
            if len(raw) != 5 or not all(math.isfinite(v) for v in raw):
                raise ValueError("adapter must return five finite grading parameters")
            if any(not -0.25 <= v <= 0.25 for v in raw[:3]) or any(not 0.0 <= v <= 3.0 for v in raw[3:]):
                raise ValueError("adapter grading parameters are outside safe bounds")
            parameters = raw
            inference = "external-adapter"
        return Prediction(profile, strength, analysis, inference, parameters)


@dataclass(frozen=True)
class CubeLUT:
    title: str
    size: int
    values: tuple[RGB, ...]
    domain_min: RGB = (0.0, 0.0, 0.0)
    domain_max: RGB = (1.0, 1.0, 1.0)

    def __post_init__(self):
        if not isinstance(self.size, int) or isinstance(self.size, bool) or not 2 <= self.size <= MAX_LUT_SIZE:
            raise ValueError(f"LUT size must be 2..{MAX_LUT_SIZE}")
        if len(self.values) != self.size ** 3:
            raise ValueError("LUT value count does not match dimensions")
        if not isinstance(self.title, str) or any(c in self.title for c in '\r\n\0"'):
            raise ValueError("unsafe LUT title")
        low, high = _rgb(self.domain_min), _rgb(self.domain_max)
        if any(a >= b for a, b in zip(low, high)):
            raise ValueError("DOMAIN_MAX must exceed DOMAIN_MIN")
        object.__setattr__(self, "domain_min", low)
        object.__setattr__(self, "domain_max", high)
        object.__setattr__(self, "values", tuple(_rgb(v) for v in self.values))

    def to_cube(self) -> str:
        lines = [f'TITLE "{self.title}"', f"LUT_3D_SIZE {self.size}",
                 "DOMAIN_MIN " + " ".join(format(v, ".9g") for v in self.domain_min),
                 "DOMAIN_MAX " + " ".join(format(v, ".9g") for v in self.domain_max)]
        lines.extend(" ".join(format(v, ".9g") for v in row) for row in self.values)
        return "\n".join(lines) + "\n"

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.to_cube().encode("utf-8")).hexdigest()

    @classmethod
    def from_cube(cls, source: str) -> "CubeLUT":
        if not isinstance(source, str) or len(source) > 8_000_000:
            raise ValueError("LUT text must not exceed 8 MB")
        title, size = "Filmtool LUT", None
        low, high, values = (0., 0., 0.), (1., 1., 1.), []
        seen = set()
        for line_no, raw in enumerate(source.splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            key = line.split(maxsplit=1)[0]
            if key in ("TITLE", "LUT_3D_SIZE", "DOMAIN_MIN", "DOMAIN_MAX"):
                if key in seen:
                    raise ValueError(f"duplicate {key} directive")
                seen.add(key)
            if key == "TITLE":
                title = line[5:].strip().strip('"')
            elif key == "LUT_3D_SIZE":
                parts = line.split()
                if len(parts) != 2 or not parts[1].isdigit():
                    raise ValueError(f"invalid LUT size on line {line_no}")
                size = int(parts[1])
                if not 2 <= size <= MAX_LUT_SIZE:
                    raise ValueError("LUT size exceeds supported limits")
            elif key in ("DOMAIN_MIN", "DOMAIN_MAX"):
                parts = line.split()
                if len(parts) != 4:
                    raise ValueError(f"invalid {key} on line {line_no}")
                if key == "DOMAIN_MIN":
                    low = _rgb([float(v) for v in parts[1:]])
                else:
                    high = _rgb([float(v) for v in parts[1:]])
            else:
                parts = line.split()
                if len(parts) != 3:
                    raise ValueError(f"invalid LUT entry on line {line_no}")
                values.append(_rgb([float(v) for v in parts]))
                if size is not None and len(values) > size ** 3:
                    raise ValueError("too many LUT entries")
        if size is None:
            raise ValueError("missing LUT_3D_SIZE")
        return cls(title, size, tuple(values), low, high)


def _transform(rgb: RGB, profile: str, strength: float,
               parameters: tuple[float, float, float, float, float] | None = None) -> RGB:
    tr, tg, tb, contrast, saturation = parameters or _PROFILES[profile]
    luma = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    output = []
    for channel, tint in zip(rgb, (tr, tg, tb)):
        contrasted = (channel - 0.5) * contrast + 0.5
        saturated = luma + (contrasted - luma) * saturation
        output.append(min(1.0, max(0.0, channel + (saturated + tint - channel) * strength)))
    return tuple(output)  # type: ignore[return-value]


def generate_lut(prediction: Prediction, size: int = 17,
                 title: str | None = None) -> CubeLUT:
    if prediction.profile not in _PROFILES:
        raise ValueError("unsupported prediction profile")
    if not isinstance(size, int) or isinstance(size, bool) or not 2 <= size <= MAX_LUT_SIZE:
        raise ValueError(f"LUT size must be 2..{MAX_LUT_SIZE}")
    values = []
    # .cube ordering: red changes fastest, then green, then blue.
    for blue_i in range(size):
        for green_i in range(size):
            for red_i in range(size):
                rgb = (red_i / (size - 1), green_i / (size - 1), blue_i / (size - 1))
                values.append(_transform(rgb, prediction.profile, prediction.strength,
                                         prediction.parameters))
    return CubeLUT(title or f"Filmtool {prediction.profile}", size, tuple(values))
