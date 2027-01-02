"""Preset loading, packaging and non-execution contract tests."""
from copy import deepcopy

import pytest

from filmtool.presets import list_prompt_presets, load_prompt_preset, validate_prompt_preset


def test_all_packaged_presets_load_and_reference_registered_templates():
    ids = list_prompt_presets()
    assert len(ids) == 4
    for ident in ids:
        preset = load_prompt_preset(ident)
        assert preset["id"] == ident
        assert preset["template_id"]
        assert preset["positive_prompt"]
        assert preset["negative_prompt"]
        assert preset["execution_boundary"]["requires_explicit_user_approval"] is True
        assert all(preset["execution_boundary"][key] is False
                   for key in ("generate", "edit", "render", "export", "upload", "delete", "overwrite"))


def test_coastal_verite_preset_remains_distinct_and_intact():
    preset = load_prompt_preset("coastal_verite_bloom")
    assert preset["template_id"] == "coastal-verite-bloom"
    assert "left third" in preset["positive_prompt"]
    assert "right negative space" in preset["positive_prompt"]
    assert preset["camera_optics"]["lens"] == "35mm"


def test_unknown_or_unsafe_presets_fail_closed():
    with pytest.raises(ValueError):
        load_prompt_preset("../coastal_verite_bloom")
    with pytest.raises(ValueError):
        load_prompt_preset("not_registered")
    unsafe = deepcopy(load_prompt_preset("coastal_verite_bloom"))
    unsafe["execution_boundary"]["render"] = True
    with pytest.raises(ValueError):
        validate_prompt_preset(unsafe)


def test_preset_schema_rejects_unknown_fields_and_wrong_templates():
    preset = deepcopy(load_prompt_preset("coastal_verite_bloom"))
    preset["unexpected"] = "ignored?"
    with pytest.raises(ValueError):
        validate_prompt_preset(preset)
    preset = deepcopy(load_prompt_preset("coastal_verite_bloom"))
    preset["template_id"] = "missing-template"
    with pytest.raises(ValueError):
        validate_prompt_preset(preset)
