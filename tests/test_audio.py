"""Tests for non-destructive audio filter chains."""

from __future__ import annotations

from filmtool.audio import AudioChain, FilterNode


def test_empty_chain():
    chain = AudioChain()
    assert chain.compile_ffmpeg_af() == ""
    assert chain.to_metadata() == []


def test_single_node_no_params():
    chain = AudioChain([FilterNode("anull")])
    assert chain.compile_ffmpeg_af() == "anull"


def test_loudnorm_chain():
    chain = AudioChain.loudnorm(I=-16, TP=-1.5, LRA=11)
    af = chain.compile_ffmpeg_af()
    assert af.startswith("loudnorm=")
    assert "I=-16" in af
    assert "TP=-1.5" in af


def test_multi_node_compilation():
    chain = (
        AudioChain()
        .add(FilterNode("loudnorm", {"I": "-16"}))
        .add(FilterNode("equalizer", {"f": "1000", "g": "3"}))
    )
    af = chain.compile_ffmpeg_af()
    assert af == "loudnorm=I=-16,equalizer=f=1000:g=3"


def test_metadata_roundtrip():
    original = (
        AudioChain()
        .add(FilterNode("compand", {"attacks": "0.3", "decays": "0.8"}))
        .add(FilterNode("agate", {"threshold": "0.1"}))
    )
    meta = original.to_metadata()
    restored = AudioChain.from_metadata(meta)
    assert restored.compile_ffmpeg_af() == original.compile_ffmpeg_af()


def test_from_metadata_none():
    chain = AudioChain.from_metadata(None)
    assert chain.compile_ffmpeg_af() == ""
