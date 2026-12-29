"""M3 acceptance: metadata round-trip and filter injection."""
import shutil

import opentimelineio as otio
import pytest

from filmtool.effects import evaluate_effects, set_effects
from filmtool.flattener import flatten_timeline
from filmtool.keyframes import Keyframe, KeyframeTrack

from .test_flattener import FPS, clip, make, pixel, render, timeline


def test_round_trip_through_otio():
    c = clip("a.mp4", 0, 2)
    set_effects(c, opacity=KeyframeTrack([Keyframe(0, 0), Keyframe(2, 1)]), x=5)
    tl = timeline([c])
    text = otio.adapters.write_to_string(tl, "otio_json")
    loaded = otio.adapters.read_from_string(text, "otio_json").tracks[0][0]
    values = evaluate_effects(loaded, 1.0)
    assert values["x"] == 5
    assert 0.4 < values["opacity"] < 0.6


def test_unknown_effect_rejected():
    with pytest.raises(ValueError):
        set_effects(clip("a.mp4", 0, 1), blur=1)


def test_filters_injected():
    c = clip("a.mp4", 0, 2)
    set_effects(c, opacity=0.5, rotate=10, saturation=0)
    graph = flatten_timeline(timeline([c]), FPS, 64, 36).filter_complex
    for name in ("eq=", "colorchannelmixer", "rotate=", "scale=", "overlay="):
        assert name in graph


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_opacity_and_position_render(tmp_path):
    red = make(tmp_path / "red.mp4", "red")
    blue = make(tmp_path / "blue.mp4", "blue")
    half = clip(blue, 0, 2)
    set_effects(half, opacity=0.5)
    out = render(timeline([clip(red, 0, 2)], [half]), tmp_path / "a.mp4", 0, 20)
    r, _, b = pixel(out, 1.0)
    assert 90 < r < 170 and 90 < b < 170
    moved = clip(blue, 0, 2)
    set_effects(moved, x=32)  # right half only
    out = render(timeline([clip(red, 0, 2)], [moved]), tmp_path / "b.mp4", 0, 20)
    r, _, b = pixel(out, 1.0)
    assert 90 < r < 170 and 90 < b < 170
