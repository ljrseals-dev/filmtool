"""Independent, deterministic analog-video effects compiled to FFmpeg filters.

This is a stylized signal-degradation model, not a physical NTSC/VHS decoder.
Settings are stored as non-destructive OTIO clip metadata and compiled into the
existing video graph; audio routing and timing are left untouched.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class AnalogVideoSettings:
    """Bounded controls for a composite-video / CRT-inspired treatment."""

    chroma_bleed: float = 0.0
    luma_noise: float = 0.0
    chroma_noise: float = 0.0
    scanline_strength: float = 0.0
    vignette: float = 0.0
    curvature: float = 0.0
    seed: int = 1

    def __post_init__(self) -> None:
        ranges = {
            "chroma_bleed": (0.0, 10.0),
            "luma_noise": (0.0, 100.0),
            "chroma_noise": (0.0, 100.0),
            "scanline_strength": (0.0, 1.0),
            "vignette": (0.0, 1.0),
            "curvature": (-0.5, 0.5),
        }
        for name, (low, high) in ranges.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be numeric")
            if not math.isfinite(float(value)) or not low <= value <= high:
                raise ValueError(f"{name} must be finite and between {low} and {high}")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise ValueError("seed must be an integer")
        if not 0 <= self.seed <= 2**31 - 1:
            raise ValueError("seed must be between 0 and 2147483647")


PRESET_SCHEMA_VERSION = 1


PRESETS: dict[str, dict[str, Any]] = {
    "composite": {"chroma_bleed": 2.0, "chroma_noise": 5.0, "seed": 17},
    "vhs_soft": {
        "chroma_bleed": 4.0, "luma_noise": 8.0, "chroma_noise": 16.0,
        "scanline_strength": 0.08, "seed": 29,
    },
    "crt": {"scanline_strength": 0.22, "vignette": 0.18, "curvature": 0.08},
}


def analog_video_settings(clip) -> AnalogVideoSettings:
    metadata = clip.metadata.get("filmtool") or {}
    if not hasattr(metadata, "get"):
        raise ValueError("filmtool metadata must be a mapping")
    raw = metadata.get("analog_video") or {}
    if not hasattr(raw, "items"):
        raise ValueError("analog_video metadata must be a mapping")
    if "schema_version" in raw:
        if raw.get("schema_version") != PRESET_SCHEMA_VERSION:
            raise ValueError("unsupported analog-video schema version")
        raw = raw.get("parameters")
        if not hasattr(raw, "items"):
            raise ValueError("analog-video parameters must be a mapping")
    allowed = set(AnalogVideoSettings.__dataclass_fields__)
    unknown = set(raw) - allowed
    if unknown:
        raise ValueError(f"unknown analog-video setting(s): {sorted(unknown)}")
    return AnalogVideoSettings(**dict(raw.items()))


def set_analog_video(clip, *, preset: str | None = None, **settings: Any) -> None:
    """Persist an independently authored analog-video treatment on an OTIO clip."""
    if preset is not None:
        if preset not in PRESETS:
            raise ValueError(f"unknown analog-video preset: {preset}")
        merged = dict(PRESETS[preset])
        merged.update(settings)
    else:
        merged = dict(settings)
    config = AnalogVideoSettings(**merged)
    metadata = clip.metadata.get("filmtool")
    if metadata is None:
        metadata = {}
    elif not hasattr(metadata, "items"):
        raise ValueError("filmtool metadata must be a mapping")
    else:
        metadata = dict(metadata.items())
    metadata["analog_video"] = {
        "schema_version": PRESET_SCHEMA_VERSION,
        "parameters": asdict(config),
    }
    clip.metadata["filmtool"] = metadata


def analog_video_filter(clip, *, stage: str = "all") -> str:
    """Return a safe FFmpeg chain for signal, display, or both stages.

    Composite chroma/noise is applied before downscaling. CRT presentation
    (curvature, vignette and scanlines) is applied after Filmtool's downscale.
    """
    if stage not in ("all", "signal", "display"):
        raise ValueError("stage must be 'all', 'signal', or 'display'")
    cfg = analog_video_settings(clip)
    signal: list[str] = []
    display: list[str] = []
    if cfg.chroma_bleed:
        shift = format(cfg.chroma_bleed, ".8g")
        signal.append(f"chromashift=cbh={shift}:crh={shift}:edge=smear")
    if cfg.luma_noise or cfg.chroma_noise:
        # A fixed seed makes the temporal noise sequence reproducible per render.
        signal.append(
            f"noise=c0s={cfg.luma_noise:.8g}:c1s={cfg.chroma_noise:.8g}:"
            f"c2s={cfg.chroma_noise:.8g}:allf=t+u:all_seed={cfg.seed}"
        )
    if cfg.curvature:
        k1 = -cfg.curvature
        display.append(f"lenscorrection=k1={k1:.8g}:k2=0:i=bilinear")
    if cfg.vignette:
        angle = 0.25 + cfg.vignette * 0.65
        display.append(f"vignette=angle={angle:.8g}")
    if cfg.scanline_strength:
        alpha = cfg.scanline_strength
        display.append(
            f"drawgrid=w=iw*2:h=2:t=1:c=black@{alpha:.8g}:replace=1"
        )
    selected = signal + display if stage == "all" else signal if stage == "signal" else display
    return ",".join(selected) + ("," if selected else "")
