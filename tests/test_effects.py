"""M3 acceptance: metadata round-trip and filter injection."""
import shutil

import opentimelineio as otio
import pytest

from filmtool.effects import effect_expression, evaluate_effects, set_effects
from filmtool.flattener import flatten_timeline
from filmtool.keyframes import Keyframe, KeyframeTrack

from test_flattener import FPS, clip, make, pixel, render, timeline


def test_round_trip_through_otio():
    c = clip("a.mp4", 0, 2)
    set_effects(c, opacity=KeyframeTrack([Keyframe(0, 0), Keyframe(2, 1)]), x=5)
    tl = timeline([c])
    text = otio.adapters.write_to_string(tl, "otio_json")
    loaded = otio.adapters.read_from_string(text, "otio_json").tracks[0][0]
    values = evaluate_effects(loaded, 1.0)
    assert values["x"] == 5
    assert 0.4 < values["opacity"] < 0.6


def test_keyframe_expression_is_per_frame_and_clamps_time():
    c = clip("a.mp4", 0, 2)
    set_effects(c, brightness=KeyframeTrack([
        Keyframe(0, -1.0), Keyframe(2, 1.0)
    ]))
    expression = effect_expression(c, "brightness", "t")
    assert "if(lt(t," in expression
    assert "-1" in expression and "1" in expression


def test_duplicate_or_non_monotonic_keyframe_times_rejected():
    with pytest.raises(ValueError, match="strictly increasing"):
        set_effects(clip("a.mp4", 0, 2), opacity=KeyframeTrack([
            Keyframe(0, 0.0), Keyframe(0, 1.0)
        ]))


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



@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_keyframed_opacity_changes_between_rendered_frames(tmp_path):
    red = make(tmp_path / "anim-red.mp4", "red")
    blue = make(tmp_path / "anim-blue.mp4", "blue")
    upper = clip(blue, 0, 2)
    set_effects(upper, opacity=KeyframeTrack([
        Keyframe(0, 0.0), Keyframe(2, 1.0)
    ]))
    out = render(
        timeline([clip(red, 0, 2)], [upper]),
        tmp_path / "animated-opacity.mp4", 0, 20,
    )
    early = pixel(out, 0.1)
    late = pixel(out, 1.8)
    assert early[0] > early[2] + 80
    assert late[2] > late[0] + 80


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_keyframed_brightness_changes_between_rendered_frames(tmp_path):
    red = make(tmp_path / "anim-brightness.mp4", "red")
    animated = clip(red, 0, 2)
    set_effects(animated, brightness=KeyframeTrack([
        Keyframe(0, -1.0), Keyframe(2, 1.0)
    ]))
    out = render(timeline([animated]), tmp_path / "animated-brightness.mp4", 0, 20)
    early = pixel(out, 0.1)
    late = pixel(out, 1.8)
    assert sum(late) > sum(early) + 80



def test_keyframed_transform_parameters_use_frame_evaluated_filters():
    c = clip("a.mp4", 0, 2)
    set_effects(
        c,
        x=KeyframeTrack([Keyframe(0, -12), Keyframe(2, 12)]),
        scale=KeyframeTrack([Keyframe(0, 0.5), Keyframe(2, 1.5)]),
        rotate=KeyframeTrack([Keyframe(0, -10), Keyframe(2, 10)]),
    )
    graph = flatten_timeline(timeline([c]), FPS, 64, 36).filter_complex
    assert "eval=frame" in graph
    assert "rotate=a='(if(lt(t," in graph
    assert "overlay=x='(W-w)/2+(if(lt(t," in graph
    assert "max(0.001,clip(" in graph
