"""Deterministic advisory cue selection and structured visual prompt composition.

This module ranks authored vocabulary against declared visual intent. It does
not inspect images, infer undocumented renderer features, or execute renders.
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

CATEGORIES = ("materials", "lighting", "geometry", "camera_post")

# Scores are authored relevance priors, not model confidence or renderer facts.
_PROFILES = {
    "industrial": {
        "terms": ("industrial", "control panel", "machine", "mechanical", "metal", "factory", "equipment", "weathered", "brushed"),
        "scores": {"PBR materials": 96, "surface imperfections": 91, "normal maps": 78, "weathering": 90, "edge wear": 94, "decals": 86, "HDRI lighting": 78, "contact shadows": 92, "ambient occlusion": 68, "bounce light": 55, "rim lighting": 38, "subsurface scattering": 0, "volumetric light": 5, "micro-bevels": 65, "panel seams": 96, "silhouette detail": 48, "procedural clutter": 22, "ACES tone mapping": 45, "depth fog": 5, "subtle bloom": 12, "depth of field": 58},
    },
    "portrait": {
        "terms": ("portrait", "character", "face", "skin", "close-up", "closeup", "cinematic character", "human"),
        "scores": {"PBR materials": 78, "surface imperfections": 88, "normal maps": 76, "weathering": 3, "edge wear": 0, "decals": 0, "HDRI lighting": 48, "contact shadows": 55, "ambient occlusion": 35, "bounce light": 82, "rim lighting": 91, "subsurface scattering": 98, "volumetric light": 18, "micro-bevels": 0, "panel seams": 0, "silhouette detail": 28, "procedural clutter": 0, "ACES tone mapping": 82, "depth fog": 0, "subtle bloom": 52, "depth of field": 94},
    },
    "product": {
        "terms": ("product", "packaging", "catalog", "studio product", "manufactured", "industrial design", "commercial product"),
        "scores": {"PBR materials": 98, "surface imperfections": 42, "normal maps": 75, "weathering": 0, "edge wear": 5, "decals": 45, "HDRI lighting": 96, "contact shadows": 94, "ambient occlusion": 35, "bounce light": 85, "rim lighting": 42, "subsurface scattering": 0, "volumetric light": 0, "micro-bevels": 91, "panel seams": 32, "silhouette detail": 52, "procedural clutter": 0, "ACES tone mapping": 68, "depth fog": 0, "subtle bloom": 0, "depth of field": 62},
    },
    "science_fiction": {
        "terms": ("science fiction", "sci-fi", "scifi", "futuristic", "spaceship", "alien", "cyberpunk", "space station"),
        "scores": {"PBR materials": 88, "surface imperfections": 65, "normal maps": 88, "weathering": 48, "edge wear": 45, "decals": 85, "HDRI lighting": 55, "contact shadows": 62, "ambient occlusion": 88, "bounce light": 65, "rim lighting": 86, "subsurface scattering": 22, "volumetric light": 91, "micro-bevels": 83, "panel seams": 76, "silhouette detail": 94, "procedural clutter": 68, "ACES tone mapping": 68, "depth fog": 88, "subtle bloom": 32, "depth of field": 54},
    },
    "architecture": {
        "terms": ("architecture", "architectural", "building", "interior", "exterior", "facade", "archviz", "architectural visualization"),
        "scores": {"PBR materials": 91, "surface imperfections": 45, "normal maps": 58, "weathering": 28, "edge wear": 12, "decals": 8, "HDRI lighting": 94, "contact shadows": 78, "ambient occlusion": 66, "bounce light": 96, "rim lighting": 22, "subsurface scattering": 12, "volumetric light": 28, "micro-bevels": 52, "panel seams": 18, "silhouette detail": 72, "procedural clutter": 18, "ACES tone mapping": 76, "depth fog": 28, "subtle bloom": 8, "depth of field": 18},
    },
    "landscape": {
        "terms": ("landscape", "nature", "forest", "mountain", "coast", "ocean", "desert", "meadow", "natural environment"),
        "scores": {"PBR materials": 76, "surface imperfections": 55, "normal maps": 72, "weathering": 22, "edge wear": 0, "decals": 0, "HDRI lighting": 84, "contact shadows": 52, "ambient occlusion": 48, "bounce light": 68, "rim lighting": 42, "subsurface scattering": 36, "volumetric light": 52, "micro-bevels": 0, "panel seams": 0, "silhouette detail": 48, "procedural clutter": 12, "ACES tone mapping": 62, "depth fog": 78, "subtle bloom": 12, "depth of field": 32},
    },
    "documentary": {
        "terms": ("documentary", "verite", "vérité", "candid", "handheld", "photojournalism", "observational"),
        "scores": {"PBR materials": 20, "surface imperfections": 52, "normal maps": 0, "weathering": 15, "edge wear": 0, "decals": 0, "HDRI lighting": 35, "contact shadows": 35, "ambient occlusion": 10, "bounce light": 35, "rim lighting": 12, "subsurface scattering": 0, "volumetric light": 12, "micro-bevels": 0, "panel seams": 0, "silhouette detail": 12, "procedural clutter": 0, "ACES tone mapping": 42, "depth fog": 18, "subtle bloom": 32, "depth of field": 72},
    },
    "coastal_verite": {
        "terms": ("coastal", "street-vendor", "street vendor", "sea haze", "soda cart", "left third", "negative space"),
        "scores": {"PBR materials": 0, "surface imperfections": 52, "normal maps": 0, "weathering": 0, "edge wear": 0, "decals": 0, "HDRI lighting": 0, "contact shadows": 0, "ambient occlusion": 0, "bounce light": 42, "rim lighting": 0, "subsurface scattering": 0, "volumetric light": 0, "micro-bevels": 0, "panel seams": 0, "silhouette detail": 0, "procedural clutter": 0, "ACES tone mapping": 0, "depth fog": 0, "subtle bloom": 35, "depth of field": 82, "off-center composition": 94},
    },
    "stylized_3d": {
        "terms": ("stylized", "stylised", "3d asset", "game asset", "hero asset", "stylized asset"),
        "scores": {"PBR materials": 76, "surface imperfections": 48, "normal maps": 52, "weathering": 30, "edge wear": 38, "decals": 25, "HDRI lighting": 72, "contact shadows": 66, "ambient occlusion": 55, "bounce light": 62, "rim lighting": 52, "subsurface scattering": 20, "volumetric light": 12, "micro-bevels": 88, "panel seams": 24, "silhouette detail": 94, "procedural clutter": 18, "ACES tone mapping": 45, "depth fog": 8, "subtle bloom": 12, "depth of field": 38},
    },
}
# Layered materials are a distinct, conditional extension of the PBR vocabulary.
_LAYERED_PBR_SCORES = {
    "industrial": 18, "portrait": 5, "product": 10, "science_fiction": 52,
    "architecture": 42, "landscape": 12, "documentary": 0, "stylized_3d": 48,
}
for _profile_name, _score in _LAYERED_PBR_SCORES.items():
    _PROFILES[_profile_name]["scores"]["Layered PBR materials"] = _score

_CUE_CATEGORY = {
    "PBR materials": "materials", "Layered PBR materials": "materials", "surface imperfections": "materials", "normal maps": "materials",
    "weathering": "materials", "edge wear": "materials", "decals": "materials",
    "HDRI lighting": "lighting", "contact shadows": "lighting", "ambient occlusion": "lighting",
    "bounce light": "lighting", "rim lighting": "lighting", "subsurface scattering": "lighting",
    "volumetric light": "lighting", "micro-bevels": "geometry", "panel seams": "geometry",
    "silhouette detail": "geometry", "procedural clutter": "geometry",
    "ACES tone mapping": "camera_post", "depth fog": "camera_post", "subtle bloom": "camera_post",
    "depth of field": "camera_post", "off-center composition": "camera_post",
}
_GENERIC = {"PBR materials": 65, "surface imperfections": 35, "normal maps": 35, "weathering": 10,
            "edge wear": 10, "decals": 12, "HDRI lighting": 55, "contact shadows": 48,
            "ambient occlusion": 25, "bounce light": 35, "rim lighting": 15,
            "subsurface scattering": 0, "volumetric light": 0, "micro-bevels": 25,
            "panel seams": 0, "silhouette detail": 20, "procedural clutter": 0,
            "ACES tone mapping": 35, "depth fog": 0, "subtle bloom": 0, "depth of field": 30, "off-center composition": 0}
_GENERIC["Layered PBR materials"] = 15


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be non-empty text")
    return value.strip()


def _matches(text: str, terms: Sequence[str]) -> int:
    folded = text.casefold()
    return sum(2 if " " in term else 1 for term in terms if term in folded)


def classify_visual_intent(visual_intent: str) -> dict[str, Any]:
    """Classify supplied intent using authored multi-cue profiles."""
    source = _text(visual_intent, "visual_intent")
    folded = source.casefold()
    ranked = sorted(
        ((name, _matches(folded, profile["terms"])) for name, profile in _PROFILES.items()),
        key=lambda item: (-item[1], item[0]),
    )
    # A broad coastal adjective alone must not reclassify an ordinary
    # documentary photograph. The specialist profile requires multiple
    # independently descriptive coastal/composition cues.
    if ranked and ranked[0][0] == "coastal_verite" and ranked[0][1] < 2:
        ranked = sorted(
            ((name, _matches(folded, profile["terms"]))
             for name, profile in _PROFILES.items() if name != "coastal_verite"),
            key=lambda item: (-item[1], item[0]),
        )
    if not ranked or ranked[0][1] == 0:
        return {"label": "general_visual", "score": 0, "alternatives": []}
    top, points = ranked[0]
    return {"label": top, "score": min(100, points * 18),
            "alternatives": [{"label": name, "score": min(100, count * 18)}
                             for name, count in ranked[1:3] if count]}


def _normalise_cues(values: Any, name: str) -> set[str]:
    if values is None:
        return set()
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, Sequence) or isinstance(values, (bytes, bytearray)):
        raise ValueError(f"{name} must be a string or sequence of strings")
    if any(not isinstance(item, str) or not item.strip() for item in values):
        raise ValueError(f"{name} must contain only non-empty strings")
    return {item.strip().casefold() for item in values}


def build_rendering_cue_plan(
    visual_intent: str,
    *,
    renderer_target: str | None = None,
    renderer_capabilities: Mapping[str, Any] | None = None,
    constraints: str | Sequence[str] | None = None,
    preferred_categories: Sequence[str] | None = None,
    avoid_cues: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Return an inspectable, advisory-only cue plan; no rendering is invoked."""
    intent = _text(visual_intent, "visual_intent")
    classification = classify_visual_intent(intent)
    profile = _PROFILES.get(classification["label"], {}).get("scores", _GENERIC)
    if preferred_categories is not None:
        if not isinstance(preferred_categories, Sequence) or isinstance(preferred_categories, (str, bytes)):
            raise ValueError("preferred_categories must be a sequence")
        unknown = set(preferred_categories) - set(CATEGORIES)
        if unknown:
            raise ValueError("unknown preferred categories: " + ", ".join(sorted(unknown)))
        preferred = set(preferred_categories)
    else:
        preferred = set(CATEGORIES)
    avoid = _normalise_cues(avoid_cues, "avoid_cues")
    if constraints is None:
        constraint_values = []
    elif isinstance(constraints, str):
        constraint_values = [constraints]
    elif isinstance(constraints, Sequence) and not isinstance(constraints, (bytes, bytearray)):
        constraint_values = list(constraints)
    else:
        raise ValueError("constraints must be text or a sequence of text")
    if any(not isinstance(item, str) for item in constraint_values):
        raise ValueError("constraints must contain only strings")
    constraint_text = " ".join(constraint_values)
    folded = (intent + " " + constraint_text).casefold()
    contradictions = []
    conflicted_cues = set()
    conflict_pairs = (
        (("shallow depth of field", "deep focus"), "shallow depth of field conflicts with deep focus", "depth of field"),
        (("volumetric light", "no fog"), "volumetric light may conflict with the no-fog constraint", "volumetric light"),
        (("heavy bloom", "preserve fine detail"), "heavy bloom may obscure the requested fine detail", "subtle bloom"),
        (("procedural clutter", "clean minimal"), "procedural clutter conflicts with a clean, minimal presentation", "procedural clutter"),
    )
    for terms, message, cue in conflict_pairs:
        if all(term in folded for term in terms):
            contradictions.append(message)
            conflicted_cues.add(cue.casefold())
    if renderer_capabilities is None:
        capabilities = {}
    elif not isinstance(renderer_capabilities, Mapping):
        raise ValueError("renderer_capabilities must be an object")
    else:
        capabilities = renderer_capabilities
    declared = capabilities.get("supported_features")
    if declared is not None and (not isinstance(declared, Sequence) or isinstance(declared, (str, bytes))):
        raise ValueError("supported_features must be a sequence when declared")
    if declared is not None and any(not isinstance(item, str) or not item.strip() for item in declared):
        raise ValueError("supported_features must contain only non-empty strings")
    declared_set = {item.strip().casefold() for item in declared} if declared is not None else None
    selected, rejected, conditional, warnings = [], [], [], []
    if declared_set is None:
        warnings.append("Renderer capability inventory was not declared; support remains unknown.")
    if renderer_target is not None and (not isinstance(renderer_target, str) or not renderer_target.strip()):
        raise ValueError("renderer_target must be non-empty text when supplied")
    if renderer_target is None:
        warnings.append("Renderer target is unspecified; compatibility is unknown.")
    version = capabilities.get("version")
    renderer_identity = capabilities.get("renderer", renderer_target)
    if renderer_identity is not None and (not isinstance(renderer_identity, str) or not renderer_identity.strip()):
        raise ValueError("renderer capability identity must be non-empty text")
    if version is not None and (not isinstance(version, str) or not version.strip()):
        raise ValueError("renderer version must be non-empty text when supplied")
    if renderer_target and renderer_identity and renderer_target.casefold() != renderer_identity.casefold():
        warnings.append("Declared renderer identity differs from renderer_target; compatibility needs review.")
    if renderer_target and not version:
        warnings.append("Renderer version is unspecified; version-dependent support is unverified.")
    for cue, category in _CUE_CATEGORY.items():
        score = int(profile.get(cue, 0))
        if category not in preferred:
            rejected.append({"cue": cue, "category": category, "score": score,
                             "reason": "Category excluded by caller preference."})
            continue
        if cue.casefold() in avoid:
            rejected.append({"cue": cue, "category": category, "score": score,
                             "reason": "Explicitly excluded by the supplied constraints."})
            continue
        if cue.casefold() in conflicted_cues:
            rejected.append({"cue": cue, "category": category, "score": score,
                             "reason": "Suppressed because the supplied prompt contains a contradictory constraint."})
            continue
        if score >= 70:
            bucket = selected
            reason = f"Strong authored relevance to {classification['label'].replace('_', ' ')} intent."
        elif score >= 30:
            bucket = conditional
            reason = "Potentially useful; include only if the shot brief or review confirms the need."
        else:
            bucket = rejected
            reason = "Low relevance to this intent; suppress to avoid decorative or unnecessary effects."
        item = {"cue": cue, "category": category, "score": score, "reason": reason}
        if bucket is selected:
            item["compatibility"] = "unknown"
            if declared_set is None:
                item["compatibility"] = "not_declared"
                warnings.append(f"{cue}: renderer capability was not declared; support is unknown.")
            elif cue.casefold() in declared_set:
                item["compatibility"] = "declared_supported"
            else:
                item["compatibility"] = "not_declared_supported"
                warnings.append(f"{cue}: target capability was not declared; do not assume support.")
        bucket.append(item)
    selected_names = {item["cue"] for item in selected}
    conditional_names = {item["cue"] for item in conditional}
    cue_relationships = {"compatible_pairs": [], "warnings": []}
    if {"PBR materials", "HDRI lighting"} <= selected_names:
        cue_relationships["compatible_pairs"].append({
            "cues": ["PBR materials", "HDRI lighting"],
            "rationale": "Environment reflections help reveal declared PBR surface response.",
        })
    if {"subsurface scattering", "bounce light"} <= selected_names:
        cue_relationships["compatible_pairs"].append({
            "cues": ["subsurface scattering", "bounce light"],
            "rationale": "Fill illumination can support readable translucent skin response; keep intensity controlled.",
        })
    if {"ambient occlusion", "contact shadows"} <= (selected_names | conditional_names):
        cue_relationships["warnings"].append(
            "Ambient occlusion and contact shadows can double-darken contact regions; compare their combined strength."
        )
    if {"volumetric light", "depth fog"} <= (selected_names | conditional_names):
        cue_relationships["warnings"].append(
            "Volumetric light and depth fog overlap in atmospheric depth; use only when both have distinct scene roles and cost is acceptable."
        )
    if {"subtle bloom", "depth of field"} <= (selected_names | conditional_names):
        cue_relationships["warnings"].append(
            "Check that bloom does not obscure the focus plane or small subject details."
        )
    if "ACES tone mapping" in selected_names and (not renderer_target or not version):
        cue_relationships["warnings"].append(
            "ACES tone mapping requires a declared color pipeline and target-version check."
        )
    assumptions = []
    if classification["label"] == "general_visual":
        assumptions.append("Intent did not match a specialist profile; general relevance priors were used.")
    if renderer_target is None and renderer_identity is None:
        assumptions.append("No renderer identity was supplied.")
    elif renderer_target is None:
        assumptions.append("Renderer capability identity was supplied without a renderer_target binding.")
    if version is None:
        assumptions.append("No renderer version was supplied; version-specific rules were not applied.")
    if declared_set is None:
        assumptions.append("No explicit supported-feature inventory was supplied.")
    if contradictions:
        warnings.extend(contradictions)
    return {
        "schema_version": 1,
        "intent_classification": classification,
        "renderer_context": {
            "target": renderer_target,
            "renderer": renderer_identity,
            "version": version,
            "capabilities_declared": declared_set is not None,
            "supported_features": sorted(declared_set) if declared_set is not None else [],
            "version_specific_rules_applied": False,
        },
        "cue_relationships": cue_relationships,
        "selected_cues": selected,
        "rejected_cues": rejected,
        "conditional_cues": conditional,
        "compatibility_warnings": sorted(set(warnings)),
        "contradictions": contradictions,
        "unresolved_assumptions": assumptions,
        "advisory_only": True,
        "execution_performed": False,
    }


_VISUAL_SECTIONS = (
    "subject_and_scene", "composition_and_framing", "camera_and_lens",
    "lighting", "materials_and_surfaces", "environmental_context",
    "atmosphere_and_mood", "color_grading", "post_processing",
    "negative_constraints", "output_requirements",
)


def compose_visual_prompt_sections(values: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize independently inspectable prompt sections without inventing facts."""
    if not isinstance(values, Mapping):
        raise ValueError("visual prompt values must be an object")
    aliases = {
        "subject_and_scene": ("subject", "scene"),
        "composition_and_framing": ("composition", "framing"),
        "camera_and_lens": ("camera", "lens"),
        "lighting": ("lighting",),
        "materials_and_surfaces": ("materials", "surfaces"),
        "environmental_context": ("environment",),
        "atmosphere_and_mood": ("atmosphere", "mood"),
        "color_grading": ("color_grading",),
        "post_processing": ("post_processing",),
        "negative_constraints": ("negative_constraints",),
        "output_requirements": ("output_requirements",),
    }
    allowed_keys = {key for group in aliases.values() for key in group}
    unknown_keys = set(values) - allowed_keys
    if unknown_keys:
        raise ValueError("unknown visual prompt fields: " + ", ".join(sorted(unknown_keys)))
    sections = {}
    for section in _VISUAL_SECTIONS:
        parts = []
        for key in aliases[section]:
            value = values.get(key)
            if value is None or value == "":
                continue
            if isinstance(value, str):
                normalized = value.strip()
                if normalized:
                    parts.append(normalized)
            elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
                if any(not isinstance(item, str) for item in value):
                    raise ValueError(f"{key} entries must be strings")
                parts.extend(item.strip() for item in value if item.strip())
            else:
                raise ValueError(f"{key} must be text or a sequence of text")
        sections[section] = parts
    return {"schema_version": 1, "sections": sections,
            "unresolved_sections": [name for name, items in sections.items() if not items],
            "advisory_only": True}
