"""Strict, local-only loading and validation for reusable prompt presets."""
from __future__ import annotations

from importlib import resources
import json
import re
from typing import Any, Mapping

from filmtool.prompting import TEMPLATE_BY_ID

_REQUIRED = {
    "schema_version", "id", "display_name", "template_id", "intent",
    "positive_prompt", "negative_prompt", "camera_optics", "composition",
    "look_controls", "control_mapping", "execution_boundary", "provenance",
}
_OPTIONAL = {"reference_image_policy"}
_EXECUTION_FLAGS = ("generate", "edit", "render", "export", "upload", "delete", "overwrite")


def validate_prompt_preset(value: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a preset document without loading providers or executing actions."""
    if not isinstance(value, Mapping):
        raise ValueError("prompt preset must be an object")
    keys = set(value)
    missing = _REQUIRED - keys
    extra = keys - _REQUIRED - _OPTIONAL
    if missing:
        raise ValueError("prompt preset missing fields: " + ", ".join(sorted(missing)))
    if extra:
        raise ValueError("prompt preset has unknown fields: " + ", ".join(sorted(extra)))
    result = dict(value)
    for key in ("schema_version", "id", "display_name", "template_id", "intent",
                "positive_prompt", "negative_prompt", "control_mapping", "provenance"):
        if not isinstance(result[key], str) or not result[key].strip():
            raise ValueError(f"{key} must be non-empty text")
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", result["id"]):
        raise ValueError("preset id must be a lowercase underscore identifier")
    if result["template_id"] not in TEMPLATE_BY_ID:
        raise ValueError("preset references an unknown prompt template")
    for key in ("camera_optics", "composition", "look_controls", "execution_boundary"):
        if not isinstance(result[key], Mapping):
            raise ValueError(f"{key} must be an object")
    boundary = result["execution_boundary"]
    expected = set(_EXECUTION_FLAGS) | {"requires_explicit_user_approval"}
    if set(boundary) != expected:
        raise ValueError("execution_boundary fields do not match the safety contract")
    if any(type(boundary[key]) is not bool for key in expected):
        raise ValueError("execution_boundary values must be booleans")
    if any(boundary[key] for key in _EXECUTION_FLAGS):
        raise ValueError("prompt presets cannot authorize media execution")
    if boundary["requires_explicit_user_approval"] is not True:
        raise ValueError("prompt presets must require explicit user approval")
    if "reference_image_policy" in result and (
        not isinstance(result["reference_image_policy"], str)
        or not result["reference_image_policy"].strip()
    ):
        raise ValueError("reference_image_policy must be non-empty text")
    return result


def list_prompt_presets() -> tuple[str, ...]:
    """Return sorted IDs of packaged JSON presets."""
    root = resources.files("prompt_presets")
    return tuple(sorted(item.name[:-5] for item in root.iterdir()
                        if item.name.endswith(".json") and item.is_file()))


def load_prompt_preset(preset_id: str) -> dict[str, Any]:
    """Load one allowlisted packaged preset and validate its complete contract."""
    if not isinstance(preset_id, str) or not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", preset_id):
        raise ValueError("invalid preset id")
    if preset_id not in list_prompt_presets():
        raise ValueError("unknown prompt preset")
    raw = resources.files("prompt_presets").joinpath(preset_id + ".json").read_text(encoding="utf-8")
    try:
        document = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("prompt preset is not valid JSON") from exc
    preset = validate_prompt_preset(document)
    if preset["id"] != preset_id:
        raise ValueError("preset filename and declared id do not match")
    return preset
