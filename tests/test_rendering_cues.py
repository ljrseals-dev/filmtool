"""Offline tests for deterministic rendering cue planning and prompt sections."""
import pytest

from filmtool.rendering_cues import (
    build_rendering_cue_plan,
    classify_visual_intent,
    compose_visual_prompt_sections,
)


def test_visual_intent_classification_distinguishes_asset_types():
    assert classify_visual_intent("Weathered industrial control panel")["label"] == "industrial"
    assert classify_visual_intent("Cinematic character close-up with skin detail")["label"] == "portrait"
    assert classify_visual_intent("Clean studio product visualization")["label"] == "product"
    assert classify_visual_intent("Science-fiction spaceship environment")["label"] == "science_fiction"
    assert classify_visual_intent("Architectural visualization of a library")["label"] == "architecture"
    assert classify_visual_intent("Natural landscape in a forested valley")["label"] == "landscape"
    assert classify_visual_intent("Observational documentary photography")["label"] == "documentary"
    assert classify_visual_intent("Stylized 3D game asset")["label"] == "stylized_3d"
    assert classify_visual_intent("Coastal vérité street photography")["label"] == "documentary"


def test_industrial_plan_selects_material_and_construction_cues():
    plan = build_rendering_cue_plan("Weathered industrial metal control panel with readable labels")
    selected = {item["cue"] for item in plan["selected_cues"]}
    rejected = {item["cue"] for item in plan["rejected_cues"]}
    assert {"PBR materials", "weathering", "edge wear", "panel seams"} <= selected
    assert "subsurface scattering" in rejected
    assert plan["advisory_only"] and plan["execution_performed"] is False
    assert any(pair["cues"] == ["PBR materials", "HDRI lighting"] for pair in plan["cue_relationships"]["compatible_pairs"])
    assert any("double-darken" in warning for warning in plan["cue_relationships"]["warnings"])


def test_product_plan_suppresses_atmospheric_effects():
    plan = build_rendering_cue_plan("Accurate studio product visualization with clean reflections")
    selected = {item["cue"] for item in plan["selected_cues"]}
    rejected = {item["cue"] for item in plan["rejected_cues"]}
    assert {"PBR materials", "HDRI lighting", "contact shadows", "micro-bevels"} <= selected
    assert {"volumetric light", "depth fog", "subtle bloom"} <= rejected


def test_capabilities_are_never_invented_and_unknowns_are_reported():
    plan = build_rendering_cue_plan(
        "Cinematic character portrait with skin subsurface scattering",
        renderer_target="Unreal Engine",
        renderer_capabilities={"renderer": "Unreal Engine", "version": "5.9",
                               "supported_features": ["subsurface scattering"]},
    )
    sss = next(item for item in plan["selected_cues"] if item["cue"] == "subsurface scattering")
    assert sss["compatibility"] == "declared_supported"
    assert plan["renderer_context"]["version"] == "5.9"
    assert plan["renderer_context"]["capabilities_declared"] is True
    assert plan["renderer_context"]["version_specific_rules_applied"] is False
    assert any("Renderer version" not in item for item in plan["compatibility_warnings"])
    unknown = build_rendering_cue_plan("Cinematic character portrait", renderer_target="Unknown renderer")
    assert any("not declared" in item for item in unknown["compatibility_warnings"])


def test_explicit_avoid_and_contradictions_are_visible():
    plan = build_rendering_cue_plan(
        "Portrait with shallow depth of field and deep focus; preserve fine detail",
        constraints="heavy bloom; preserve fine detail",
        avoid_cues=["subtle bloom"],
    )
    assert plan["contradictions"]
    rejected = {item["cue"] for item in plan["rejected_cues"]}
    assert {"depth of field", "subtle bloom"} <= rejected
    assert plan["compatibility_warnings"]


def test_category_preference_and_invalid_inputs_fail_closed():
    plan = build_rendering_cue_plan("Industrial control panel", preferred_categories=["materials"])
    assert all(item["category"] == "materials" for item in plan["selected_cues"])
    with pytest.raises(ValueError):
        build_rendering_cue_plan("x", preferred_categories=["unknown"])
    with pytest.raises(ValueError):
        build_rendering_cue_plan("x", renderer_capabilities={"supported_features": "all"})
    with pytest.raises(ValueError):
        build_rendering_cue_plan("x", renderer_capabilities=[])


def test_visual_prompt_sections_are_independently_inspectable():
    result = compose_visual_prompt_sections({
        "subject": "Soda cart vendor", "scene": "Coastal beach",
        "composition": ["left-third subject", "right-side negative space"],
        "camera": "handheld 35mm", "lighting": "natural daylight",
        "materials": ["painted cart", "weathered metal"],
        "negative_constraints": "no centered studio portrait",
        "output_requirements": ["16:9", "documentary still"],
    })
    assert result["sections"]["subject_and_scene"] == ["Soda cart vendor", "Coastal beach"]
    assert result["sections"]["composition_and_framing"] == ["left-third subject", "right-side negative space"]
    assert "lighting" not in result["unresolved_sections"]
    assert "post_processing" in result["unresolved_sections"]
    with pytest.raises(ValueError):
        compose_visual_prompt_sections({"camera": 42})
    with pytest.raises(ValueError):
        compose_visual_prompt_sections({"unknown": "not silently ignored"})
    blank = compose_visual_prompt_sections({"camera": "   "})
    assert "camera_and_lens" in blank["unresolved_sections"]
