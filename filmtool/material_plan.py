"""Deterministic, non-executing validation for declarative PBR material plans.

This module validates plan structure and bounded parameters only. It does not
generate pixels, evaluate material graphs, render previews, or export assets.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any

SCHEMA_VERSION = "filmtool.material-plan.v1"
SUPPORTED_FAMILIES = frozenset({
    "stone", "wood", "metal", "ceramic", "leather", "fabric", "snow", "moss",
})
SUPPORTED_MAPS = frozenset({
    "albedo", "normal", "roughness", "height", "snow", "moss",
    "metallic", "ambient_occlusion",
})
REQUIRED_MAPS = frozenset({"albedo", "normal", "roughness", "height"})
PLAN_FIELDS = frozenset({
    "schema_version", "material_family", "seed", "resolution",
    "tileable", "parameters", "requested_maps",
})
PARAMETER_FIELDS = frozenset({
    "base_color", "roughness", "metallic", "normal_strength", "height_scale",
})


def _finite_number(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def validate_material_plan(plan: Any) -> dict[str, Any]:
    """Validate a JSON-like material plan without executing any operation.

    The returned fingerprint covers the exact accepted plan representation.
    A passing result is not evidence that a renderer, texture generator, graph,
    export, or external DCC application has accepted the material.
    """
    errors: list[str] = []
    if not isinstance(plan, dict):
        return {
            "schema_version": "filmtool.material-plan-validation.v1",
            "status": "FAIL",
            "errors": ["material plan must be an object"],
            "plan_sha256": None,
            "execution_authorized": False,
            "rendering": "NOT EXECUTED",
            "export": "NOT EXECUTED",
            "generated_pixel_validation": "NOT RUN",
            "external_interchange_validation": "NOT RUN",
        }

    unknown = set(plan) - PLAN_FIELDS
    missing = PLAN_FIELDS - set(plan)
    if unknown:
        errors.append("unknown plan fields: " + ", ".join(sorted(unknown)))
    if missing:
        errors.append("missing plan fields: " + ", ".join(sorted(missing)))

    if plan.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION!r}")

    family = plan.get("material_family")
    if not isinstance(family, str) or family not in SUPPORTED_FAMILIES:
        errors.append("material_family must be one of the eight supported families")

    seed = plan.get("seed")
    if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed <= 0xFFFFFFFF:
        errors.append("seed must be an integer in 0..4294967295")

    resolution = plan.get("resolution")
    if (
        not isinstance(resolution, int)
        or isinstance(resolution, bool)
        or not 16 <= resolution <= 8192
    ):
        errors.append("resolution must be an integer in 16..8192")

    if type(plan.get("tileable")) is not bool:
        errors.append("tileable must be a boolean")

    parameters = plan.get("parameters")
    if not isinstance(parameters, dict):
        errors.append("parameters must be an object")
        parameters = {}
    else:
        extra_parameters = set(parameters) - PARAMETER_FIELDS
        if extra_parameters:
            errors.append(
                "unknown parameters: " + ", ".join(sorted(extra_parameters))
            )

    if "base_color" in parameters:
        color = parameters["base_color"]
        if (
            not isinstance(color, (list, tuple))
            or len(color) != 3
            or not all(_finite_number(channel) and 0.0 <= float(channel) <= 1.0
                       for channel in color)
        ):
            errors.append("base_color must contain three finite channels in 0..1")

    for key in ("roughness", "metallic"):
        if key in parameters and (
            not _finite_number(parameters[key])
            or not 0.0 <= float(parameters[key]) <= 1.0
        ):
            errors.append(f"{key} must be finite and in 0..1")

    for key in ("normal_strength", "height_scale"):
        if key in parameters and (
            not _finite_number(parameters[key])
            or not 0.0 <= float(parameters[key]) <= 10.0
        ):
            errors.append(f"{key} must be finite and in 0..10")

    maps = plan.get("requested_maps")
    if not isinstance(maps, list) or not all(isinstance(item, str) for item in maps):
        errors.append("requested_maps must be an array of map names")
        maps = []
    else:
        if len(maps) != len(set(maps)):
            errors.append("requested_maps must not contain duplicates")
        unsupported = set(maps) - SUPPORTED_MAPS
        if unsupported:
            errors.append("unsupported maps: " + ", ".join(sorted(unsupported)))
        absent = REQUIRED_MAPS - set(maps)
        if absent:
            errors.append("required maps missing: " + ", ".join(sorted(absent)))

    fingerprint = None
    if not errors:
        try:
            canonical = json.dumps(
                plan, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")
            fingerprint = hashlib.sha256(canonical).hexdigest()
        except (TypeError, ValueError) as exc:
            errors.append(f"plan is not canonical JSON data: {exc}")

    return {
        "schema_version": "filmtool.material-plan-validation.v1",
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "plan_sha256": fingerprint,
        "checks": {
            "plan_structure": "PASS" if not (unknown or missing) else "FAIL",
            "parameter_bounds": "PASS" if not any(
                "parameter" in item or "base_color" in item
                or "roughness" in item or "metallic" in item
                or "normal_strength" in item or "height_scale" in item
                for item in errors
            ) else "FAIL",
            "map_selection": "PASS" if isinstance(plan.get("requested_maps"), list)
            and not any("requested_maps" in item or "maps" in item for item in errors)
            else "FAIL",
            "deterministic_fingerprint": "PASS" if fingerprint else "NOT AVAILABLE",
        },
        "validation_scope": (
            "Declarative plan structure and parameter bounds only; no generated "
            "pixel data, graph evaluation, renderer output, or interchange file "
            "has been inspected."
        ),
        "execution_authorized": False,
        "rendering": "NOT EXECUTED",
        "export": "NOT EXECUTED",
        "generated_pixel_validation": "NOT RUN",
        "external_interchange_validation": "NOT RUN",
    }
}
