import pytest
import opentimelineio as otio
from filmtool.color_grading import (GradeSettings, preset, set_timeline_grade,
    clear_timeline_grade, timeline_grade, grade_filter, suggest_scene_grade,
    set_timeline_lut, clear_timeline_lut, timeline_lut)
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

def test_grade_is_compiled_after_timeline_composite():
    from filmtool.flattener import flatten_timeline
    tl = otio.schema.Timeline(name="render-grade")
    track = otio.schema.Track(kind=otio.schema.TrackKind.Video)
    track.append(otio.schema.Clip(
        name="fixture",
        media_reference=otio.schema.ExternalReference(target_url="/tmp/filmtool-grade-fixture.mp4"),
        source_range=otio.opentime.TimeRange(
            start_time=otio.opentime.RationalTime(0, 24),
            duration=otio.opentime.RationalTime(24, 24)),
    ))
    tl.tracks.append(track)
    set_timeline_grade(tl, preset("classic-noir", .4))
    graph = flatten_timeline(tl, 24, 64, 36)
    assert "colorbalance=" in graph.filter_complex
    assert ":pl=1" in graph.filter_complex
    assert graph.filter_complex.index("colorbalance=") > graph.filter_complex.index("overlay=") if "overlay=" in graph.filter_complex else True


def test_timeline_lut_is_non_destructive_adjustable_and_reversible(tmp_path):
    from filmtool.flattener import flatten_timeline
    tl = otio.schema.Timeline(name="neural-lut")
    track = otio.schema.Track(kind=otio.schema.TrackKind.Video)
    track.append(otio.schema.Clip(
        name="fixture",
        media_reference=otio.schema.ExternalReference(target_url="/tmp/filmtool-lut-fixture.mp4"),
        source_range=otio.opentime.TimeRange(
            start_time=otio.opentime.RationalTime(0, 24),
            duration=otio.opentime.RationalTime(24, 24)),
    ))
    tl.tracks.append(track)
    lut = tmp_path / "trained.cube"
    lut.write_text("LUT_3D_SIZE 33\n" + "0 0 0\n" * (33 ** 3), encoding="utf-8")
    set_timeline_lut(tl, str(lut), 0.35)
    assert timeline_lut(tl) == (str(lut.resolve()), 0.35)
    graph = flatten_timeline(tl, 24, 64, 36)
    assert "lut3d=file=" in graph.filter_complex
    assert "blend=all_expr=" in graph.filter_complex
    assert "B*0.35" in graph.filter_complex
    clear_timeline_lut(tl)
    assert timeline_lut(tl) is None
    restored = flatten_timeline(tl, 24, 64, 36)
    assert "lut3d=file=" not in restored.filter_complex


def test_timeline_lut_rejects_bad_file_and_intensity(tmp_path):
    tl = otio.schema.Timeline(name="bad-lut")
    with pytest.raises(ValueError):
        set_timeline_lut(tl, str(tmp_path / "missing.cube"))
    lut = tmp_path / "look.cube"
    lut.write_text("LUT_3D_SIZE 33\n" + "0 0 0\n" * (33 ** 3))
    with pytest.raises(ValueError):
        set_timeline_lut(tl, str(lut), float("nan"))


def test_timeline_lut_hash_provenance_fails_closed_on_modified_file(tmp_path):
    tl = otio.schema.Timeline(name="lut-provenance")
    lut = tmp_path / "pinned.cube"
    lut.write_text("LUT_3D_SIZE 33\n" + "0 0 0\n" * (33 ** 3), encoding="utf-8")
    set_timeline_lut(tl, str(lut), source_commit="5ee212cde9d906a4ed9571327e890ee240845e20")
    assert timeline_lut(tl) == (str(lut.resolve()), 1.0)
    lut.write_text("LUT_3D_SIZE 33\n" + "1 1 1\n" * (33 ** 3), encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        timeline_lut(tl)
