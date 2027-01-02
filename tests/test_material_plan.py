import copy

import pytest

from filmtool.material_plan import SCHEMA_VERSION, validate_material_plan


def valid_plan():
    return {
        "schema_version": SCHEMA_VERSION,
        "material_family": "metal",
        "seed": 42,
        "resolution": 512,
        "tileable": True,
        "parameters": {
            "base_color": [0.72, 0.74, 0.78],
            "roughness": 0.32,
            "metallic": 1.0,
            "normal_strength": 2.0,
            "height_scale": 1.0,
        },
        "requested_maps": [
            "albedo", "normal", "roughness", "height", "metallic",
            "ambient_occlusion",
        ],
    }


def test_material_plan_validation_is_deterministic_and_non_executing():
    plan = valid_plan()
    first = validate_material_plan(plan)
    second = validate_material_plan(copy.deepcopy(plan))
    assert first["status"] == "PASS"
    assert first["plan_sha256"] == second["plan_sha256"]
    assert len(first["plan_sha256"]) == 64
    assert first["execution_authorized"] is False
    assert first["rendering"] == "NOT EXECUTED"
    assert first["export"] == "NOT EXECUTED"
    assert first["generated_pixel_validation"] == "NOT RUN"
    assert first["external_interchange_validation"] == "NOT RUN"


@pytest.mark.parametrize(
    "field,value",
    [
        ("seed", True),
        ("seed", -1),
        ("resolution", 8),
        ("resolution", 8193),
        ("tileable", 1),
        ("material_family", "unknown-renderer"),
    ],
)
def test_material_plan_rejects_invalid_scalar_contracts(field, value):
    plan = valid_plan()
    plan[field] = value
    result = validate_material_plan(plan)
    assert result["status"] == "FAIL"
    assert result["plan_sha256"] is None


@pytest.mark.parametrize(
    "parameter,value",
    [
        ("roughness", 1.1),
        ("metallic", -0.1),
        ("normal_strength", float("nan")),
        ("height_scale", float("inf")),
        ("base_color", [0.1, 0.2, 1.1]),
        ("base_color", [0.1, 0.2]),
    ],
)
def test_material_plan_rejects_out_of_range_or_nonfinite_parameters(parameter, value):
    plan = valid_plan()
    plan["parameters"][parameter] = value
    assert validate_material_plan(plan)["status"] == "FAIL"


def test_material_plan_rejects_unknown_fields_and_missing_required_maps():
    plan = valid_plan()
    plan["execute"] = True
    plan["requested_maps"].remove("normal")
    result = validate_material_plan(plan)
    assert result["status"] == "FAIL"
    assert any("unknown plan fields" in error for error in result["errors"])
    assert any("required maps missing" in error for error in result["errors"])
    assert result["execution_authorized"] is False


def test_material_plan_rejects_duplicate_and_unsupported_maps():
    plan = valid_plan()
    plan["requested_maps"] = [
        "albedo", "normal", "roughness", "height", "normal", "renderer-native",
    ]
    result = validate_material_plan(plan)
    assert result["status"] == "FAIL"
    assert any("duplicates" in error for error in result["errors"])
    assert any("unsupported maps" in error for error in result["errors"])


def test_material_plan_requires_json_object():
    assert validate_material_plan([])["status"] == "FAIL"
