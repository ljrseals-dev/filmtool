import math

import opentimelineio as otio
import pytest

from filmtool.audio import AudioChain
from filmtool.effects import evaluate_effects, set_effects
from filmtool.mixing import chain_suffix, get_chain, set_chain
from filmtool.project import Project


def test_effects_and_audio_chain_survive_project_save_reload(tmp_path):
    project = Project.create(tmp_path / "project")
    clip = otio.schema.Clip(
        name="scene",
        media_reference=otio.schema.ExternalReference(target_url=str(tmp_path / "source.mp4")),
        source_range=otio.opentime.TimeRange(
            otio.opentime.RationalTime(0, 24),
            otio.opentime.RationalTime(48, 24),
        ),
    )
    project.timeline.tracks[0].append(clip)
    set_effects(clip, brightness=0.2, contrast=1.2, saturation=0.8, opacity=0.75)
    chain = AudioChain().volume(0.8).fade_in(0.25).fade_out(1.5, 0.5)
    set_chain(clip, chain)
    project.save()

    loaded = Project.load(project.root)
    restored = loaded.timeline.tracks[0][0]
    values = evaluate_effects(restored, 1.0)
    assert values["brightness"] == pytest.approx(0.2)
    assert values["contrast"] == pytest.approx(1.2)
    assert values["opacity"] == pytest.approx(0.75)
    assert "volume=volume=0.8" in chain_suffix(restored)
    suffix = chain_suffix(restored)
    assert "afade=" in suffix and "t=in" in suffix
    assert "afade=" in suffix and "t=out" in suffix
    assert get_chain(restored) is not None


def test_effect_values_reject_nonfinite_and_out_of_range():
    clip = otio.schema.Clip()
    with pytest.raises(ValueError):
        set_effects(clip, brightness=2.0)
    with pytest.raises(ValueError):
        set_effects(clip, contrast=float("nan"))
    with pytest.raises(ValueError):
        set_effects(clip, scale=0)
