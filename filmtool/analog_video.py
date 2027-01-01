"""Independent, deterministic analog-video effects compiled to FFmpeg filters.

This is a stylized signal-degradation model, not a physical NTSC/VHS decoder.
Settings are stored as non-destructive OTIO clip metadata and compiled into the
existing video graph; audio routing and timing are left untouched.

Tape-generation loss is cumulative and nonlinear: each copy retains a fraction
of the remaining signal quality. It is not implemented as repeated generic
noise multiplication. Mechanical and magnetic phenomena are explicitly
approximated by bounded image-domain filters.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class AnalogVideoSettings:
    """Bounded controls for composite-video, VHS and CRT-inspired treatments."""

    chroma_bleed: float = 0.0
    luma_noise: float = 0.0
    chroma_noise: float = 0.0
    scanline_strength: float = 0.0
    vignette: float = 0.0
    curvature: float = 0.0
    tape_wear: float = 0.0
    tracking_error: float = 0.0
    dropout_rate: float = 0.0
    tape_generation: int = 0
    head_switching: float = 0.0
    time_base_error: float = 0.0
    seed: int = 1

    def __post_init__(self) -> None:
        ranges = {
            "chroma_bleed": (0.0, 10.0),
            "luma_noise": (0.0, 100.0),
            "chroma_noise": (0.0, 100.0),
            "scanline_strength": (0.0, 1.0),
            "vignette": (0.0, 1.0),
            "curvature": (-0.5, 0.5),
            "tape_wear": (0.0, 1.0),
            "tracking_error": (0.0, 1.0),
            "dropout_rate": (0.0, 1.0),
            "head_switching": (0.0, 1.0),
            "time_base_error": (0.0, 1.0),
        }
        for name, (low, high) in ranges.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be numeric")
            if not math.isfinite(float(value)) or not low <= value <= high:
                raise ValueError(f"{name} must be finite and between {low} and {high}")
        if isinstance(self.tape_generation, bool) or not isinstance(self.tape_generation, int):
            raise ValueError("tape_generation must be an integer")
        if not 0 <= self.tape_generation <= 10:
            raise ValueError("tape_generation must be between 0 and 10")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise ValueError("seed must be an integer")
        if not 0 <= self.seed <= 2**31 - 1:
            raise ValueError("seed must be between 0 and 2147483647")


PRESET_SCHEMA_VERSION = 1

PRESETS: dict[str, dict[str, Any]] = {
    "composite": {"chroma_bleed": 2.0, "chroma_noise": 5.0, "seed": 17},
    "vhs_soft": {
        "chroma_bleed": 4.0, "luma_noise": 8.0, "chroma_noise": 16.0,
        "scanline_strength": 0.08, "tape_wear": 0.12, "seed": 29,
    },
    "crt": {"scanline_strength": 0.22, "vignette": 0.18, "curvature": 0.08},
    "vhs_consumer": {
        "chroma_bleed": 3.0, "luma_noise": 5.0, "chroma_noise": 12.0,
        "tape_wear": 0.18, "tracking_error": 0.12, "dropout_rate": 0.04,
        "head_switching": 0.12, "time_base_error": 0.08, "seed": 41,
    },
    "vhs_worn": {
        "chroma_bleed": 5.0, "luma_noise": 12.0, "chroma_noise": 24.0,
        "tape_wear": 0.72, "tracking_error": 0.62, "dropout_rate": 0.28,
        "tape_generation": 3, "head_switching": 0.48,
        "time_base_error": 0.42, "seed": 73,
    },
    "vhs_ep_lp": {
        "chroma_bleed": 4.5, "luma_noise": 9.0, "chroma_noise": 20.0,
        "tape_wear": 0.42, "tracking_error": 0.38, "dropout_rate": 0.16,
        "tape_generation": 2, "head_switching": 0.35,
        "time_base_error": 0.28, "seed": 59,
    },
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
    allowed = set(AnalogVideoSettings.__dataclass_fields__)
    unknown = set(merged) - allowed
    if unknown:
        raise ValueError(f"unknown analog-video setting(s): {sorted(unknown)}")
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


def _tape_filters(cfg: AnalogVideoSettings) -> list[str]:
    """Compile bounded tape approximations; no physical magnetic accuracy claimed."""
    generation_loss = 1.0 - (1.0 - 0.075) ** cfg.tape_generation
    wear = min(1.0, cfg.tape_wear + generation_loss)
    tracking = min(1.0, cfg.tracking_error + generation_loss * 0.55)
    dropout = min(1.0, cfg.dropout_rate + generation_loss * 0.18)
    filters: list[str] = []

    # Repeated copying progressively removes remaining high-frequency detail
    # and increases chroma/luma instability through a compounded quality-loss
    # curve, rather than applying an arbitrary generation multiplier.
    if generation_loss > 0:
        sigma = 0.15 + 2.4 * generation_loss
        filters.append(f"gblur=sigma={sigma:.8g}")
    if wear or generation_loss:
        luma = 2.0 + 22.0 * wear + 18.0 * generation_loss
        chroma = 4.0 + 34.0 * wear + 26.0 * generation_loss
        filters.append(
            f"noise=c0s={luma:.8g}:c1s={chroma:.8g}:c2s={chroma:.8g}:"
            f"allf=t+u:all_seed={cfg.seed}"
        )
    if tracking:
        # A slow, bounded wave approximates line displacement/flagging. This
        # does not model capstan, drum, servo or actual time-base circuitry.
        amplitude = 1.0 + 7.0 * tracking
        filters.append(f"wave=amplitude={amplitude:.8g}:frequency=0.00625:speed=0.7")
        if tracking >= 0.05:
            filters.append(
                f"drawbox=x=0:y=ih*0.18:w=iw:h=2:color=white@"
                f"{min(0.35, tracking * 0.35):.8g}:t=fill"
            )
    if dropout:
        # Deterministic pseudo-periodic dropout events; not a stochastic
        # particle/head-contact simulation. Seed changes the repeat phase.
        threshold = dropout * 100.0
        filters.append(
            f"drawbox=x=0:y='mod(n*17+{cfg.seed},ih)':w=iw:h=2:"
            f"color=black@{min(0.92, 0.25 + dropout * 0.67):.8g}:t=fill:"
            f"enable='lt(mod(n*37+{cfg.seed},100),{threshold:.8g})'"
        )
    if cfg.head_switching:
        alpha = min(0.85, cfg.head_switching * 0.72)
        filters.append(
            f"drawbox=x=0:y=ih*0.94:w=iw:h=ih*0.06:"
            f"color=black@{alpha:.8g}:t=fill"
        )
    if cfg.time_base_error:
        amplitude = 1.0 + cfg.time_base_error * 5.0
        filters.append(f"wave=amplitude={amplitude:.8g}:frequency=0.0104167:speed=1.1")
    return filters


def analog_video_filter(clip, *, stage: str = "all") -> str:
    """Return a safe FFmpeg chain for signal, tape, display, or all stages.

    Composite chroma/noise and image-domain tape approximations are applied
    before downscaling. CRT presentation (curvature, vignette and scanlines)
    is applied after Filmtool's downscale.
    """
    if stage not in ("all", "signal", "tape", "display"):
        raise ValueError("stage must be 'all', 'signal', 'tape', or 'display'")
    cfg = analog_video_settings(clip)
    signal: list[str] = []
    display: list[str] = []
    if cfg.chroma_bleed:
        shift = format(cfg.chroma_bleed, ".8g")
        signal.append(f"chromashift=cbh={shift}:crh={shift}:edge=smear")
    if cfg.luma_noise or cfg.chroma_noise:
        signal.append(
            f"noise=c0s={cfg.luma_noise:.8g}:c1s={cfg.chroma_noise:.8g}:"
            f"c2s={cfg.chroma_noise:.8g}:allf=t+u:all_seed={cfg.seed}"
        )
    tape = _tape_filters(cfg)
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
    selected = (
        signal + tape + display if stage == "all"
        else signal if stage == "signal"
        else tape if stage == "tape"
        else display
    )
    return ",".join(selected)
