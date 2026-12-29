"""Tests for cubic-bezier keyframe evaluation."""

from __future__ import annotations

import pytest

from filmtool.keyframes import Keyframe, KeyframeTrack, _cubic_bezier


def test_linear_interpolation_default_handles():
    track = KeyframeTrack(
        [
            Keyframe(0.0, 0.0),
            Keyframe(1.0, 10.0),
        ]
    )
    # Default handles are mild ease; value at midpoint should be near 5
    mid = track.value_at(0.5)
    assert 3.0 < mid < 7.0


def test_endpoints():
    track = KeyframeTrack(
        [
            Keyframe(0.0, 2.0),
            Keyframe(2.0, 8.0),
        ]
    )
    assert track.value_at(0.0) == 2.0
    assert track.value_at(2.0) == 8.0
    assert track.value_at(-1.0) == 2.0
    assert track.value_at(3.0) == 8.0


def test_empty_track():
    track = KeyframeTrack([])
    assert track.value_at(0.5) == 0.0


def test_single_key():
    track = KeyframeTrack([Keyframe(1.0, 42.0)])
    assert track.value_at(0.0) == 42.0
    assert track.value_at(1.0) == 42.0
    assert track.value_at(5.0) == 42.0


def test_explicit_bezier_handles():
    # Ease-in/out that should land close to linear at 0.5
    track = KeyframeTrack(
        [
            Keyframe(0.0, 0.0, out_handle=(0.42, 0.0)),
            Keyframe(1.0, 1.0, in_handle=(0.58, 1.0)),
        ]
    )
    v = track.value_at(0.5)
    assert 0.4 < v < 0.6


def test_serialisation_roundtrip():
    original = KeyframeTrack(
        [
            Keyframe(0.0, 0.0, out_handle=(0.3, 0.1)),
            Keyframe(1.5, 100.0, in_handle=(0.7, 0.9)),
        ]
    )
    data = original.to_list()
    restored = KeyframeTrack.from_list(data)
    for t in [0.0, 0.5, 1.0, 1.5]:
        assert abs(original.value_at(t) - restored.value_at(t)) < 1e-9


def test_cubic_bezier_endpoints():
    # P0=(0,0) P3=(1,1); any handles → y(0)=0, y(1)=1
    assert abs(_cubic_bezier(0.0, (0.25, 0.1), (0.75, 0.9)) - 0.0) < 1e-6
    assert abs(_cubic_bezier(1.0, (0.25, 0.1), (0.75, 0.9)) - 1.0) < 1e-6
