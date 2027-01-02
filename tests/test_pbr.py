import json

import pytest

from filmtool.pbr import (
    PBRMaterial, RendererCapabilities, allocate_texture_resolution,
    build_pbr_prompt, quality_profile, resolve_render_features, select_material_lod, PBR_PRESET_ID,
)


def test_material_serialization_is_deterministic_and_complete():
    material = PBRMaterial(
        "weathered oak", "wood",
        maps=("albedo", "normal", "roughness", "ambient_occlusion", "height"),
        roughness=0.82,
        imperfections=("surface_grain", "edge_wear", "dust"),
    )
    assert json.loads(material.to_json())["family"] == "wood"
    assert material.to_json() == material.to_json()


@pytest.mark.parametrize("kwargs", [
    {"family": "plastic"},
    {"metallic": float("nan")},
    {"roughness": 1.1},
    {"opacity": -0.1},
    {"base_color": "red"},
    {"maps": ("normal", "normal")},
    {"maps": ("magic",)},
    {"imperfections": ("glitter",)},
])
def test_invalid_materials_fail_closed(kwargs):
    values = {"name": "test", "family": "metal"}
    values.update(kwargs)
    with pytest.raises(ValueError):
        PBRMaterial(**values)


@pytest.mark.parametrize("name", ["preview", "balanced", "cinematic", "master"])
def test_quality_profiles_are_bounded(name):
    profile = quality_profile(name)
    assert profile.max_texture_resolution in (1024, 2048, 4096, 8192)
    assert profile.texture_budget_mb > 0


def test_texture_allocator_respects_budget_and_screen_demand():
    preview = allocate_texture_resolution(8000, 5, "preview")
    master = allocate_texture_resolution(8000, 5, "master")
    assert preview.resolution <= 1024
    assert master.resolution >= preview.resolution
    assert master.estimated_memory_mb <= master.budget_mb


def test_texture_allocator_rejects_bad_inputs():
    with pytest.raises(ValueError):
        allocate_texture_resolution(0, 4)
    with pytest.raises(ValueError):
        allocate_texture_resolution(1024, 0)
    with pytest.raises(ValueError):
        allocate_texture_resolution(1024, 4, importance=0)


def test_feature_resolution_never_claims_unsupported_backend_features():
    requested = ("pom", "stochastic_pom", "image_based_lighting")
    result = resolve_render_features(requested, RendererCapabilities(pom=True))
    assert result == {
        "enabled": ("pom",),
        "unsupported": ("image_based_lighting", "stochastic_pom"),
    }


def test_prompt_preset_is_reusable_and_discloses_backend_boundary():
    material = PBRMaterial("brushed steel", "metal", maps=("albedo", "normal", "roughness", "metallic"))
    prompt = build_pbr_prompt("A close-up of a vintage camera", materials=(material,), profile="cinematic")
    assert "PBR MASTER" in prompt
    assert "vintage camera" in prompt
    assert "brushed steel" in prompt
    assert "descriptive prompt intent only" in prompt
    assert "up to 4096px" in prompt


def test_prompt_uses_explicit_capabilities_when_supplied():
    prompt = build_pbr_prompt(
        "A rain-soaked alley", profile="master",
        renderer_capabilities=RendererCapabilities(pom=True, texture_streaming=True),
    )
    assert "Backend-supported requested features: pom, texture_streaming" in prompt
    assert "Unsupported requested features:" in prompt



def test_distance_lod_is_monotonic_and_validated():
    assert select_material_lod(2, 5, 20) == "high_detail"
    assert select_material_lod(10, 5, 20) == "medium_detail"
    assert select_material_lod(50, 5, 20) == "low_detail"
    with pytest.raises(ValueError):
        select_material_lod(10, 20, 5)


def test_registered_pbr_preset_identifier():
    assert PBR_PRESET_ID == "photorealistic_pbr_master"


def test_renderer_capability_flags_must_be_explicit_booleans():
    with pytest.raises(ValueError):
        RendererCapabilities(pom="yes")
    with pytest.raises(ValueError):
        resolve_render_features((None,), RendererCapabilities())
