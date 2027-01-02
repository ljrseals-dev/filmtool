"""Declarative PBR material intelligence and hardware-neutral quality planning.

This module describes and validates materials and rendering intent. It does not
implement a 3D renderer; executable shader features require a backend capability
contract and must never be inferred from prompt vocabulary alone.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
import re
from typing import Iterable, Mapping

MAP_TYPES = frozenset({
    "albedo", "normal", "roughness", "metallic", "ambient_occlusion",
    "height", "displacement", "opacity", "emissive", "subsurface",
})
MATERIAL_FAMILIES = frozenset({
    "wood", "stone", "concrete", "brick", "metal", "glass", "leather",
    "fabric", "skin", "organic", "ceramic", "water", "paint", "weathered",
})
IMPERFECTIONS = frozenset({
    "scratches", "surface_grain", "edge_wear", "fingerprints", "dust",
    "corrosion", "micro_roughness", "weathering", "procedural_variation",
})
RESOLUTIONS = (512, 1024, 2048, 4096, 8192)
QUALITY_PROFILES = {
    "preview": {"max_texture_resolution": 1024, "texture_budget_mb": 128, "pom": False, "stochastic": False, "advanced_lighting": False, "streaming": False},
    "balanced": {"max_texture_resolution": 2048, "texture_budget_mb": 512, "pom": True, "stochastic": False, "advanced_lighting": False, "streaming": True},
    "cinematic": {"max_texture_resolution": 4096, "texture_budget_mb": 2048, "pom": True, "stochastic": True, "advanced_lighting": True, "streaming": True},
    "master": {"max_texture_resolution": 8192, "texture_budget_mb": 4096, "pom": True, "stochastic": True, "advanced_lighting": True, "streaming": True},
}


def _unit_interval(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number in [0, 1]")
    result = float(value)
    if not math.isfinite(result) or not 0.0 <= result <= 1.0:
        raise ValueError(f"{name} must be a finite number in [0, 1]")
    return result


@dataclass(frozen=True)
class PBRMaterial:
    name: str
    family: str
    maps: tuple[str, ...] = ("albedo", "normal", "roughness")
    base_color: str = "#808080"
    metallic: float = 0.0
    roughness: float = 0.5
    opacity: float = 1.0
    emissive: float = 0.0
    subsurface: float = 0.0
    height_scale: float = 0.0
    imperfections: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("material name must be non-empty")
        if not isinstance(self.family, str) or self.family not in MATERIAL_FAMILIES:
            raise ValueError(f"unsupported material family: {self.family}")
        if not isinstance(self.maps, tuple) or len(set(self.maps)) != len(self.maps):
            raise ValueError("maps must be a tuple of unique supported map names")
        unknown_maps = set(self.maps) - MAP_TYPES
        if unknown_maps:
            raise ValueError("unsupported maps: " + ", ".join(sorted(unknown_maps)))
        if not isinstance(self.imperfections, tuple) or len(set(self.imperfections)) != len(self.imperfections):
            raise ValueError("imperfections must be a tuple of unique supported names")
        unknown = set(self.imperfections) - IMPERFECTIONS
        if unknown:
            raise ValueError("unsupported imperfections: " + ", ".join(sorted(unknown)))
        if not isinstance(self.base_color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", self.base_color):
            raise ValueError("base_color must be a six-digit #RRGGBB value")
        for field in ("metallic", "roughness", "opacity", "emissive", "subsurface", "height_scale"):
            object.__setattr__(self, field, _unit_interval(field, getattr(self, field)))

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class PBRQualityProfile:
    name: str
    max_texture_resolution: int
    texture_budget_mb: int
    pom: bool
    stochastic: bool
    advanced_lighting: bool
    streaming: bool


def quality_profile(name: str) -> PBRQualityProfile:
    if not isinstance(name, str) or name.lower() not in QUALITY_PROFILES:
        raise ValueError("quality profile must be preview, balanced, cinematic, or master")
    values = QUALITY_PROFILES[name.lower()]
    return PBRQualityProfile(name.lower(), **values)


@dataclass(frozen=True)
class TextureAllocation:
    resolution: int
    estimated_memory_mb: float
    map_count: int
    budget_mb: int


def allocate_texture_resolution(
    projected_size_px: int,
    map_count: int,
    profile: str | PBRQualityProfile = "balanced",
    *,
    importance: float = 1.0,
    bytes_per_pixel: int = 4,
) -> TextureAllocation:
    """Choose a power-of-two texture size under the profile's approximate budget.

    Estimate assumes a full mip chain (4/3 area multiplier) and uncompressed
    bytes_per_pixel. Real GPU formats, residency and driver overhead vary.
    """
    selected = quality_profile(profile) if isinstance(profile, str) else profile
    if not isinstance(selected, PBRQualityProfile):
        raise ValueError("profile must be a profile name or PBRQualityProfile")
    for label, value, minimum in (("projected_size_px", projected_size_px, 1), ("map_count", map_count, 1), ("bytes_per_pixel", bytes_per_pixel, 1)):
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise ValueError(f"{label} must be an integer >= {minimum}")
    importance = _unit_interval("importance", importance)
    if importance == 0:
        raise ValueError("importance must be greater than zero")
    target = min(selected.max_texture_resolution, max(512, int(projected_size_px * importance)))
    desired = next((size for size in RESOLUTIONS if size >= target), 8192)
    candidates = [size for size in RESOLUTIONS if size <= min(desired, selected.max_texture_resolution)]
    budget = selected.texture_budget_mb
    for resolution in reversed(candidates):
        memory = (resolution * resolution * map_count * bytes_per_pixel * (4.0 / 3.0)) / (1024.0 * 1024.0)
        if memory <= budget:
            return TextureAllocation(resolution, round(memory, 3), map_count, budget)
    raise ValueError("texture budget is too small for the minimum supported allocation")


def select_material_lod(distance: float, near_distance: float, mid_distance: float) -> str:
    """Select descriptive detail tier; actual switching belongs to a renderer."""
    values = (distance, near_distance, mid_distance)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) for value in values):
        raise ValueError("LOD distances must be finite numbers")
    distance, near_distance, mid_distance = map(float, values)
    if near_distance < 0 or mid_distance <= near_distance or distance < 0:
        raise ValueError("LOD thresholds must satisfy 0 <= near < mid and distance >= 0")
    if distance <= near_distance:
        return "high_detail"
    if distance <= mid_distance:
        return "medium_detail"
    return "low_detail"


@dataclass(frozen=True)
class RendererCapabilities:
    """Explicit backend claims; all features default to unsupported."""
    pom: bool = False
    stochastic_pom: bool = False
    micro_displacement: bool = False
    micro_shadowing: bool = False
    stochastic_sampling: bool = False
    texture_streaming: bool = False
    image_based_lighting: bool = False
    global_illumination: bool = False
    reflection_probes: bool = False
    subsurface_scattering: bool = False
    aces_tonemapping: bool = False

    def __post_init__(self) -> None:
        if any(not isinstance(value, bool) for value in asdict(self).values()):
            raise ValueError("renderer capability flags must be booleans")


def resolve_render_features(
    requested: Iterable[str], capabilities: RendererCapabilities
) -> dict[str, tuple[str, ...]]:
    """Separate executable features from unsupported requests without guessing."""
    if not isinstance(capabilities, RendererCapabilities):
        raise ValueError("capabilities must be a RendererCapabilities instance")
    supported = {name for name, enabled in asdict(capabilities).items() if enabled}
    requested_items = tuple(requested)
    if any(not isinstance(name, str) for name in requested_items):
        raise ValueError("requested renderer feature names must be strings")
    requested_set = set(requested_items)
    known = set(asdict(capabilities))
    unknown = requested_set - known
    if unknown:
        raise ValueError("unknown renderer features: " + ", ".join(sorted(unknown)))
    return {
        "enabled": tuple(sorted(requested_set & supported)),
        "unsupported": tuple(sorted(requested_set - supported)),
    }


PBR_PRESET_ID = "photorealistic_pbr_master"


PBR_MASTER_PROMPT = (
    "Create a photorealistic cinematic scene using physically based materials, "
    "complete PBR material properties, realistic surface imperfections, accurate "
    "roughness and metallic response, detailed normal mapping, physically plausible "
    "lighting and reflections, realistic micro-surface detail, natural material "
    "variation, and appropriate parallax depth. Preserve the original artistic "
    "identity, composition, camera characteristics, and environmental continuity. "
    "Avoid artificial plastic-looking surfaces, excessive gloss, repetitive "
    "textures, and physically implausible reflections."
)


def build_pbr_prompt(
    scene_description: str,
    *,
    materials: Iterable[PBRMaterial] = (),
    profile: str = "balanced",
    renderer_capabilities: RendererCapabilities | None = None,
) -> str:
    """Build a deterministic prompt; backend claims are reported, never invented."""
    if not isinstance(scene_description, str) or not scene_description.strip():
        raise ValueError("scene_description must be non-empty")
    selected = quality_profile(profile)
    material_items = tuple(materials)
    if any(not isinstance(item, PBRMaterial) for item in material_items):
        raise ValueError("materials must contain PBRMaterial instances")
    material_data = [item.to_dict() for item in material_items]
    requested = []
    if selected.pom:
        requested.append("pom")
    if selected.stochastic:
        requested.extend(("stochastic_pom", "stochastic_sampling"))
    if selected.advanced_lighting:
        requested.extend(("image_based_lighting", "global_illumination", "reflection_probes", "aces_tonemapping"))
    if selected.streaming:
        requested.append("texture_streaming")
    resolution = f"up to {selected.max_texture_resolution}px subject to screen-space demand and memory budget"
    capability_note = "Renderer execution capabilities are unverified; treat advanced effects as descriptive prompt intent only."
    if renderer_capabilities is not None:
        result = resolve_render_features(requested, renderer_capabilities)
        capability_note = (
            "Backend-supported requested features: " + (", ".join(result["enabled"]) or "none") +
            ". Unsupported requested features: " + (", ".join(result["unsupported"]) or "none") + "."
        )
    material_json = json.dumps(material_data, sort_keys=True, separators=(",", ":"))
    return (
        f"SCENE\n{scene_description.strip()}\n\nPBR MASTER\n{PBR_MASTER_PROMPT}"
        f"\n\nMATERIAL SPECIFICATIONS (structured data)\n{material_json}"
        f"\n\nQUALITY PROFILE\n{selected.name}; texture resolution {resolution}; "
        f"approximate material texture budget {selected.texture_budget_mb} MiB."
        f"\n\nRENDERER CAPABILITY BOUNDARY\n{capability_note}"
    )
