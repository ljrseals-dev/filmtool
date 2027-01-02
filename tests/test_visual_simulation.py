"""Tests for renderer-neutral deterministic visual simulation."""
import pytest

from filmtool.visual_simulation import (
    CAMERAS, SCENARIOS, build_visual_scene, playback_time, sample_animation,
    scenario_events,
)


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_all_scenarios_build_a_safe_scene(scenario):
    scene = build_visual_scene(scenario)
    assert scene["simulation_only"] is True
    assert scene["hardware_connected"] is False
    assert scene["physical_actions_authorized"] is False
    assert scene["events"] == scenario_events(scenario)
    assert len(scene["objects"]) >= 4


@pytest.mark.parametrize("camera", CAMERAS)
def test_all_camera_presets_are_registered(camera):
    assert build_visual_scene(camera=camera)["camera"]["name"] == camera


def test_animation_samples_are_deterministic_and_clamped():
    scene = build_visual_scene()
    assert sample_animation(scene, 2.0)["carousel_rotation_degrees"] == 90.0
    assert sample_animation(scene, 3.0)["carousel_rotation_degrees"] == 135.0
    assert sample_animation(scene, -5)["door_open_fraction"] == 0.0
    assert sample_animation(scene, 999) == sample_animation(scene, scene["duration_seconds"])


def test_playback_pause_speed_and_end_clamp():
    assert playback_time(2, 2, 10) == 4
    assert playback_time(2, 2, 10, paused=True) == 0
    assert playback_time(20, 1, 10) == 10


@pytest.mark.parametrize("kwargs", [
    {"scenario": "unknown"}, {"camera": "fisheye"}, {"duration": 0},
    {"duration": float("nan")}, {"duration": True},
])
def test_invalid_scene_configuration_fails_closed(kwargs):
    with pytest.raises(ValueError):
        build_visual_scene(**kwargs)


@pytest.mark.parametrize("args", [
    (-1, 1, 10, False), (1, 0, 10, False), (1, 9, 10, False),
    (1, 1, 0, False), (float("inf"), 1, 10, False),
])
def test_invalid_playback_parameters_are_rejected(args):
    with pytest.raises(ValueError):
        playback_time(*args)


def test_scenario_events_are_returned_as_independent_values():
    first = scenario_events("normal_operation")
    first[0]["label"] = "mutated"
    assert scenario_events("normal_operation")[0]["label"] == "Reminder acknowledged"
