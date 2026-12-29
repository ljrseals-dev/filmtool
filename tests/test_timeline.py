"""Tests for OTIO timeline construction and hashing."""

from __future__ import annotations

import opentimelineio as otio

from filmtool.timeline import (
    ScriptLine,
    build_timeline_from_script,
    timeline_hash,
    attach_audio_chain,
    get_audio_chain_metadata,
)


def test_build_from_script_with_durations():
    lines = [
        ScriptLine("a", "Alice", "Hello", measured_duration=1.5),
        ScriptLine("b", "Bob", "World", measured_duration=2.0),
    ]
    tl = build_timeline_from_script(lines, fps=30.0)
    assert isinstance(tl, otio.schema.Timeline)
    assert len(tl.tracks) == 1
    track = tl.tracks[0]
    # Two clips, no pauses → two children
    assert len(list(track)) == 2
    clips = [c for c in track if isinstance(c, otio.schema.Clip)]
    assert len(clips) == 2
    assert clips[0].name == "a"
    assert clips[1].name == "b"


def test_pending_measure_becomes_gap():
    lines = [ScriptLine("x", "X", "Pending")]
    tl = build_timeline_from_script(lines, fps=24.0)
    track = tl.tracks[0]
    children = list(track)
    assert len(children) == 1
    assert isinstance(children[0], otio.schema.Gap)
    assert children[0].metadata["filmtool"]["pending_measure"] is True


def test_timeline_hash_stable():
    lines = [
        ScriptLine("a", "A", "Hi", measured_duration=1.0),
    ]
    tl1 = build_timeline_from_script(lines, fps=30.0)
    tl2 = build_timeline_from_script(lines, fps=30.0)
    assert timeline_hash(tl1) == timeline_hash(tl2)


def test_timeline_hash_changes_on_edit():
    lines_a = [ScriptLine("a", "A", "Hi", measured_duration=1.0)]
    lines_b = [ScriptLine("a", "A", "Hi", measured_duration=2.0)]
    tl_a = build_timeline_from_script(lines_a, fps=30.0)
    tl_b = build_timeline_from_script(lines_b, fps=30.0)
    assert timeline_hash(tl_a) != timeline_hash(tl_b)


def test_audio_chain_metadata_roundtrip():
    lines = [ScriptLine("a", "A", "Hi", measured_duration=1.0)]
    tl = build_timeline_from_script(lines, fps=30.0)
    clip = next(c for c in tl.tracks[0] if isinstance(c, otio.schema.Clip))
    chain_data = [{"name": "loudnorm", "params": {"I": "-16"}}]
    attach_audio_chain(clip, chain_data)
    recovered = get_audio_chain_metadata(clip)
    # OTIO stores sequences as AnyVector; compare by value
    assert list(recovered) == chain_data
    assert dict(recovered[0]["params"]) == chain_data[0]["params"]
