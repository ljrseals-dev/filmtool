"""Semantic fixture-contract tests for rendering vocabulary scenarios.

These tests validate authored relevance oracles by intent dimensions and cue
roles. They do not evaluate model-generated answers or claim renderer output.
"""
import json
from pathlib import Path

from filmtool.prompting import TEMPLATE_BY_ID
from filmtool.rendering_cues import build_rendering_cue_plan

SCENARIOS = json.loads(
    (Path(__file__).parent / "fixtures" / "rendering_vocabulary_scenarios.json")
    .read_text(encoding="utf-8")
)["cases"]

CATEGORIES = {"materials", "lighting", "geometry", "camera_post"}


def test_eight_rendering_asset_types_have_distinct_semantic_oracles():
    assert len(SCENARIOS) == 8
    assert len({case["id"] for case in SCENARIOS}) == 8
    assert {case["asset_type"] for case in SCENARIOS} == {
        "weathered industrial control panel",
        "cinematic character close-up",
        "science-fiction environment",
        "product visualization",
        "documentary photography",
        "coastal vérité scene",
        "architectural environment",
        "natural landscape photography",
    }
    assert all(case["intent_dimensions"] for case in SCENARIOS)
    assert len({tuple(case["intent_dimensions"]) for case in SCENARIOS}) == 8


def test_rendering_scenario_cues_are_rationalized_by_visual_function():
    for case in SCENARIOS:
        required = case["required_cues"]
        conditional = case["conditional_cues"]
        assert set(required) == CATEGORIES
        assert set(conditional) == CATEGORIES
        assert set(case["relevance_rationale"]) == CATEGORIES
        for category in CATEGORIES:
            assert isinstance(required[category], list)
            assert isinstance(conditional[category], list)
            if required[category]:
                assert case["relevance_rationale"][category].strip()
        all_selected = {
            cue for values in required.values() for cue in values
        } | {
            cue for values in conditional.values() for cue in values
        }
        assert not (all_selected & set(case["avoid_cues"]))


def test_rendering_scenarios_do_not_force_every_vocabulary_cue():
    cue_sets = [
        {
            cue for values in case["required_cues"].values() for cue in values
        }
        for case in SCENARIOS
    ]
    # Intent-specific selections must differ; a universal effects checklist fails.
    assert len({frozenset(cues) for cues in cue_sets}) == len(SCENARIOS)
    for case in SCENARIOS:
        assert case["avoid_cues"]
        assert case["acceptance"]
        assert any(
            phrase in " ".join(case["acceptance"]).lower()
            for phrase in ("cost", "excluded", "not", "conditional", "avoid", "checked")
        )


def test_rendering_scenario_fixture_ids_are_not_misrepresented_as_playbook_eval_ids():
    # The catalogue's existing 30 prompt fixtures remain unchanged; these are a
    # separate semantic acceptance set for the rendering-vocabulary playbook.
    template = TEMPLATE_BY_ID["rendering-vocabulary"]
    assert "film-render-vocabulary-001" in template.evaluation_case_ids
    assert len(SCENARIOS) == 8


def test_authored_scenario_tiers_match_deterministic_cue_plan():
    for case in SCENARIOS:
        plan = build_rendering_cue_plan(case["visual_intent"])
        selected = {item["cue"] for item in plan["selected_cues"]}
        conditional = {item["cue"] for item in plan["conditional_cues"]}
        required = {cue for values in case["required_cues"].values() for cue in values}
        optional = {cue for values in case["conditional_cues"].values() for cue in values}
        assert required <= selected, case["id"]
        assert optional <= conditional, case["id"]


def test_coastal_verite_has_distinct_composition_cues_without_forcing_bloom():
    case = next(item for item in SCENARIOS if item["id"] == "film-render-coastal-verite-001")
    plan = build_rendering_cue_plan(case["visual_intent"])
    selected = {item["cue"] for item in plan["selected_cues"]}
    conditional = {item["cue"] for item in plan["conditional_cues"]}
    assert plan["intent_classification"]["label"] == "coastal_verite"
    assert "off-center composition" in selected
    assert "depth of field" in selected
    assert "subtle bloom" in conditional
