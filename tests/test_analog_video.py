import opentimelineio as otio
import pytest

from filmtool.analog_video import (
    AnalogVideoSettings, analog_video_filter, analog_video_settings,
    set_analog_video,
)
from filmtool.flattener import flatten_timeline
from test_flattener import FPS, clip, timeline


def test_settings_validate_boundaries_and_reject_non_finite():
    AnalogVideoSettings(chroma_bleed=10, luma_noise=100, scanline_strength=1)
    with pytest.raises(ValueError):
        AnalogVideoSettings(chroma_bleed=10.01)
    with pytest.raises(ValueError):
        AnalogVideoSettings(vignette=float("nan"))
    with pytest.raises(ValueError):
        AnalogVideoSettings(seed=True)


def test_preset_persists_through_otio_round_trip():
    item = clip("source.mp4", 0, 2)
    set_analog_video(item, preset="vhs_soft", chroma_bleed=5)
    encoded = otio.adapters.write_to_string(timeline([item]), "otio_json")
    restored = otio.adapters.read_from_string(encoded, "otio_json").tracks[0][0]
    stored = restored.metadata["filmtool"]["analog_video"]
    assert stored["schema_version"] == 1
    cfg = analog_video_settings(restored)
    assert cfg.chroma_bleed == 5
    assert cfg.chroma_noise == 16
    assert cfg.seed == 29


def test_filter_is_deterministic_and_contains_only_validated_values():
    item = clip("source.mp4", 0, 2)
    set_analog_video(
        item, chroma_bleed=3, luma_noise=4, chroma_noise=8,
        scanline_strength=0.2, vignette=0.1, curvature=0.05, seed=123,
    )
    first = analog_video_filter(item)
    assert first == analog_video_filter(item)
    assert "chromashift=" in first
    assert "all_seed=123" in first
    assert "drawgrid=" in first
    assert "lenscorrection=" in first
    assert "vignette=" in first
    assert "chromashift=" in analog_video_filter(item, stage="signal")
    assert "drawgrid=" in analog_video_filter(item, stage="display")


def test_unknown_settings_and_presets_are_rejected():
    item = clip("source.mp4", 0, 2)
    with pytest.raises(ValueError, match="unknown"):
        set_analog_video(item, invented=2)
    with pytest.raises(ValueError, match="unknown analog-video preset"):
        set_analog_video(item, preset="not-a-preset")


def test_flattener_applies_analog_effect_without_touching_audio_graph():
    item = clip("source.mp4", 0, 2)
    set_analog_video(item, chroma_bleed=2, scanline_strength=0.1)
    graph = flatten_timeline(timeline([item]), FPS, 64, 36)
    assert "chromashift=" in graph.filter_complex
    assert "drawgrid=" in graph.filter_complex
    assert graph.filter_complex.index("chromashift=") < graph.filter_complex.index("drawgrid=")
    item2 = clip("source.mp4", 0, 2)
    set_analog_video(item2, tape_wear=0.5, tracking_error=0.2, scanline_strength=0.1)
    tape_graph = flatten_timeline(timeline([item2]), FPS, 64, 36)
    assert "wave=" in tape_graph.filter_complex
    assert tape_graph.filter_complex.index("wave=") < tape_graph.filter_complex.index("drawgrid=")
    assert "[aout]" in graph.filter_complex


def test_unknown_schema_version_fails_closed():
    item = clip("source.mp4", 0, 2)
    item.metadata["filmtool"] = {
        "analog_video": {"schema_version": 99, "parameters": {}}
    }
    with pytest.raises(ValueError, match="unsupported analog-video schema"):
        analog_video_settings(item)


def test_vhs_preset_compiles_tape_degradation_stages_deterministically():
    item = clip("source.mp4", 0, 2)
    set_analog_video(item, preset="vhs_worn")
    first = analog_video_filter(item, stage="tape")
    assert first == analog_video_filter(item, stage="tape")
    assert "gblur=" in first
    assert "noise=" in first
    assert "wave=" in first
    assert "drawbox=" in first
    assert "all_seed=73" in first


def test_tape_generation_loss_is_cumulative_and_monotonic():
    one = clip("source.mp4", 0, 2)
    three = clip("source.mp4", 0, 2)
    set_analog_video(one, tape_generation=1)
    set_analog_video(three, tape_generation=3)
    one_filter = analog_video_filter(one, stage="tape")
    three_filter = analog_video_filter(three, stage="tape")
    assert one_filter != three_filter
    assert "gblur=" in one_filter and "gblur=" in three_filter
    assert float(three_filter.split("gblur=sigma=")[1].split(",")[0]) > float(
        one_filter.split("gblur=sigma=")[1].split(",")[0]
    )


def test_vhs_parameters_validate_ranges_and_types():
    with pytest.raises(ValueError, match="tape_generation"):
        AnalogVideoSettings(tape_generation=11)
    with pytest.raises(ValueError, match="tracking_error"):
        AnalogVideoSettings(tracking_error=1.01)
    with pytest.raises(ValueError, match="dropout_rate"):
        AnalogVideoSettings(dropout_rate=float("nan"))
    with pytest.raises(ValueError, match="tape_generation"):
        AnalogVideoSettings(tape_generation=True)


def test_legacy_analog_metadata_remains_compatible():
    item = clip("source.mp4", 0, 2)
    set_analog_video(item, chroma_bleed=2.0)
    cfg = analog_video_settings(item)
    assert cfg.chroma_bleed == 2.0
    assert cfg.tape_generation == 0
    assert analog_video_filter(item, stage="tape") == ""
