"""Non-destructive timeline-wide cinematic grading primitives."""
from __future__ import annotations
from dataclasses import dataclass
import math
import hashlib
from typing import Iterable, Sequence

@dataclass(frozen=True)
class GradeSettings:
    profile: str = "neutral"
    shadows: tuple[float, float, float] = (0.0, 0.0, 0.0)
    midtones: tuple[float, float, float] = (0.0, 0.0, 0.0)
    highlights: tuple[float, float, float] = (0.0, 0.0, 0.0)
    contrast: float = 1.0
    saturation: float = 1.0
    intensity: float = 1.0
    skin_tone_protection: bool = True

    def __post_init__(self):
        if self.profile not in LOOKS and self.profile != "custom":
            raise ValueError("unsupported grading profile")
        for name in ("shadows", "midtones", "highlights"):
            values = getattr(self, name)
            if len(values) != 3 or any(not math.isfinite(float(v)) or not -1 <= float(v) <= 1 for v in values):
                raise ValueError(f"{name} must contain three finite values in -1..1")
            object.__setattr__(self, name, tuple(float(v) for v in values))
        for name, low, high in (("contrast", 0.0, 3.0), ("saturation", 0.0, 3.0), ("intensity", 0.0, 1.0)):
            value = float(getattr(self, name))
            if not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f"{name} must be finite and in {low}..{high}")
            object.__setattr__(self, name, value)
        if type(self.skin_tone_protection) is not bool:
            raise ValueError("skin_tone_protection must be boolean")

LOOKS = frozenset({"neutral", "film-noir", "neo-noir", "hollywood-warm", "hollywood-cool", "music-video", "classic-noir", "1970s-sci-fi", "natural-documentary", "warm-vintage"})
# Values are authored original starting points, not emulations of a specific film.
def preset(name: str, intensity: float = 1.0, skin_tone_protection: bool = True) -> GradeSettings:
    values = {
        "neutral": ((0,0,0),(0,0,0),(0,0,0),1.0,1.0),
        "film-noir": ((-0.04,-0.02,0.03),(-0.01,0,0.02),(0.04,0.02,-0.02),1.28,0.72),
        "neo-noir": ((-0.025,-0.005,0.035),(-0.01,0.005,0.025),(0.025,0.015,-0.005),1.18,0.9),
        "hollywood-warm": ((0.015,0.005,-0.02),(0.025,0.01,-0.015),(0.04,0.02,-0.025),1.06,0.98),
        "hollywood-cool": ((-0.025,0.0,0.035),(-0.01,0.005,0.025),(0.015,0.01,0.02),1.06,0.96),
        "music-video": ((-0.01,0.0,0.025),(0.01,-0.005,0.02),(0.025,0.0,0.025),1.14,1.12),
        "classic-noir": ((-0.04,-0.02,0.03),(-0.01,0,0.02),(0.04,0.02,-0.02),1.25,0.45),
        "1970s-sci-fi": ((-0.025,-0.005,0.025),(0.015,0.005,-0.01),(0.03,0.015,-0.02),1.08,0.68),
        "natural-documentary": ((0,0,0),(0.005,0.002,-0.003),(0.005,0.002,-0.003),1.02,0.85),
        "warm-vintage": ((0.01,0,-0.01),(0.02,0.005,-0.015),(0.035,0.015,-0.025),1.05,0.75),
    }
    if name not in values: raise ValueError("unsupported grading profile")
    sh, mid, hi, contrast, saturation = values[name]
    return GradeSettings(name, sh, mid, hi, contrast, saturation, intensity, skin_tone_protection)

def set_timeline_grade(timeline, settings: GradeSettings) -> None:
    if not isinstance(settings, GradeSettings): raise TypeError("settings must be GradeSettings")
    metadata = timeline.metadata.get("filmtool")
    if metadata is None: metadata = {}
    elif not hasattr(metadata, "items"): raise ValueError("timeline filmtool metadata must be a mapping")
    metadata = dict(metadata.items())
    metadata["grade"] = {
        "profile": settings.profile, "shadows": list(settings.shadows),
        "midtones": list(settings.midtones), "highlights": list(settings.highlights),
        "contrast": settings.contrast, "saturation": settings.saturation,
        "intensity": settings.intensity, "skin_tone_protection": settings.skin_tone_protection,
    }
    timeline.metadata["filmtool"] = metadata

def clear_timeline_grade(timeline) -> None:
    metadata = timeline.metadata.get("filmtool")
    if metadata is None: return
    if not hasattr(metadata, "items"): raise ValueError("timeline filmtool metadata must be a mapping")
    metadata = dict(metadata.items()); metadata.pop("grade", None)
    if metadata: timeline.metadata["filmtool"] = metadata
    else: timeline.metadata.pop("filmtool", None)

def timeline_grade(timeline) -> GradeSettings | None:
    metadata = timeline.metadata.get("filmtool") or {}
    if not hasattr(metadata, "get"): raise ValueError("timeline filmtool metadata must be a mapping")
    raw = metadata.get("grade")
    if raw is None: return None
    if not hasattr(raw, "get"): raise ValueError("timeline grade metadata must be a mapping")
    return GradeSettings(
        profile=raw.get("profile", "custom"), shadows=tuple(raw.get("shadows", (0,0,0))),
        midtones=tuple(raw.get("midtones", (0,0,0))), highlights=tuple(raw.get("highlights", (0,0,0))),
        contrast=raw.get("contrast", 1), saturation=raw.get("saturation", 1),
        intensity=raw.get("intensity", 1), skin_tone_protection=raw.get("skin_tone_protection", True))

def grade_filter(settings: GradeSettings) -> str:
    if settings.intensity == 0: return ""
    def scaled(values): return tuple(v * settings.intensity for v in values)
    sh, mid, hi = scaled(settings.shadows), scaled(settings.midtones), scaled(settings.highlights)
    preserve = "1" if settings.skin_tone_protection else "0"
    contrast = 1 + (settings.contrast - 1) * settings.intensity
    saturation = 1 + (settings.saturation - 1) * settings.intensity
    # FFmpeg colorbalance preserve=1 conserves luma; this is a conservative
    # chroma-preserving safeguard, not semantic face/skin segmentation.
    return ("colorbalance="
        f"rs={sh[0]:.6g}:gs={sh[1]:.6g}:bs={sh[2]:.6g}:"
        f"rm={mid[0]:.6g}:gm={mid[1]:.6g}:bm={mid[2]:.6g}:"
        f"rh={hi[0]:.6g}:gh={hi[1]:.6g}:bh={hi[2]:.6g}:pl={preserve},"
        f"eq=contrast={contrast:.6g}:saturation={saturation:.6g}")

def suggest_scene_grade(pixels: Iterable[Sequence[float]]) -> GradeSettings:
    samples = [tuple(float(c) for c in p) for p in pixels]
    if not samples: raise ValueError("scene analysis requires RGB samples")
    if any(len(p) != 3 or any(not math.isfinite(c) or not 0 <= c <= 1 for c in p) for p in samples):
        raise ValueError("RGB samples must be finite triples in 0..1")
    luma = [0.2126*r + 0.7152*g + 0.0722*b for r,g,b in samples]
    mean = sum(luma)/len(luma)
    clipped = sum(max(p) >= .995 for p in samples)/len(samples)
    if mean < .32: return preset("film-noir", .45 if clipped > .08 else .65)
    if mean > .72 or clipped > .12: return preset("hollywood-cool", .35)
    return preset("hollywood-warm", .45)


def set_timeline_lut(timeline, lut_path: str, intensity: float = 1.0, source_commit: str | None = None) -> None:
    """Attach a validated external .cube LUT non-destructively to a timeline."""
    from pathlib import Path
    path = Path(lut_path).expanduser().resolve()
    if not path.is_file() or path.suffix.lower() != ".cube":
        raise ValueError("timeline LUT must reference an existing .cube file")
    from .neural_lut_adapter import _validate_cube
    _validate_cube(path)
    value = float(intensity)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError("LUT intensity must be finite and in 0..1")
    # Restrict filter-graph metacharacters rather than risk FFmpeg option injection.
    if any(char in str(path) for char in (":", "'", ",", "[", "]", ";", "\n", "\r", "\\")):
        raise ValueError("LUT path contains unsupported FFmpeg filter characters")
    metadata = timeline.metadata.get("filmtool")
    if metadata is None:
        metadata = {}
    elif not hasattr(metadata, "items"):
        raise ValueError("timeline filmtool metadata must be a mapping")
    metadata = dict(metadata.items())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if source_commit is not None and (len(source_commit) != 40 or any(ch not in "0123456789abcdef" for ch in source_commit.lower())):
        raise ValueError("source_commit must be a 40-character hexadecimal Git SHA")
    metadata["neural_lut"] = {"path": str(path), "intensity": value, "sha256": digest, "source_commit": source_commit}
    timeline.metadata["filmtool"] = metadata


def clear_timeline_lut(timeline) -> None:
    metadata = timeline.metadata.get("filmtool")
    if metadata is None:
        return
    if not hasattr(metadata, "items"):
        raise ValueError("timeline filmtool metadata must be a mapping")
    metadata = dict(metadata.items())
    metadata.pop("neural_lut", None)
    if metadata:
        timeline.metadata["filmtool"] = metadata
    else:
        timeline.metadata.pop("filmtool", None)


def timeline_lut(timeline) -> tuple[str, float] | None:
    metadata = timeline.metadata.get("filmtool") or {}
    if not hasattr(metadata, "get"):
        raise ValueError("timeline filmtool metadata must be a mapping")
    raw = metadata.get("neural_lut")
    if raw is None:
        return None
    if not hasattr(raw, "get"):
        raise ValueError("timeline LUT metadata must be a mapping")
    from pathlib import Path
    path = Path(str(raw.get("path", "")))
    intensity = float(raw.get("intensity", 1.0))
    if path.suffix.lower() != ".cube" or not path.is_file():
        raise ValueError("timeline LUT file is missing or invalid")
    from .neural_lut_adapter import _validate_cube
    _validate_cube(path)
    expected_hash = str(raw.get("sha256", ""))
    actual_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    if len(expected_hash) != 64 or actual_hash != expected_hash:
        raise ValueError("timeline LUT hash mismatch; refusing unverified LUT content")
    if not math.isfinite(intensity) or not 0.0 <= intensity <= 1.0:
        raise ValueError("timeline LUT intensity must be finite and in 0..1")
    if any(char in str(path) for char in (":", "'", ",", "[", "]", ";", "\n", "\r", "\\")):
        raise ValueError("LUT path contains unsupported FFmpeg filter characters")
    return str(path), intensity
