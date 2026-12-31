import pytest
import opentimelineio as otio
from filmtool.color_grading import (GradeSettings, preset, set_timeline_grade,
    clear_timeline_grade, timeline_grade, grade_filter, suggest_scene_grade)
from filmtool.colorization_adapter import colorize_frames

def test_timeline_grade_round_trip_and_reversal():
    tl = otio.schema.Timeline(name="grade")
    settings = preset("film-noir", .6)
    set_timeline_grade(tl, settings)
    assert timeline_grade(tl) == settings
    clear_timeline_grade(tl)
    assert timeline_grade(tl) is None

def test_grade_filter_is_bounded_and_skin_protective():
    f = grade_filter(preset("hollywood-warm", .5))
    assert "colorbalance=" in f and ":pl=1" in f and "eq=contrast=" in f
    assert grade_filter(preset("neutral", 0)) == ""
    with pytest.raises(ValueError): GradeSettings(intensity=2)

def test_scene_suggestions_are_deterministic():
    dark = [(0.05,0.06,0.08)] * 4
    assert suggest_scene_grade(dark) == suggest_scene_grade(dark)
    assert suggest_scene_grade(dark).profile == "film-noir"
    assert suggest_scene_grade([(0.9,0.9,0.9)]).profile == "hollywood-cool"

def test_colorization_adapter_is_independent_and_reversible():
    frames = ("original-a", "original-b")
    skipped, none = colorize_frames(frames)
    assert skipped.status.value == "skipped" and none is None
    class Adapter:
        name = "test-colorizer"
        def colorize(self, frames, *, scene_context=None):
            return tuple(x + "-color" for x in frames)
    result, output = colorize_frames(frames, Adapter(), enabled=True)
    assert result.ok and output.frames == ("original-a-color", "original-b-color")
    assert frames == ("original-a", "original-b")
    failed, none = colorize_frames(frames, enabled=True)
    assert failed.status.value == "skipped" and none is None
