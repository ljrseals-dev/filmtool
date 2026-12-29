import pytest
from filmtool.keyframes import Keyframe, KeyframeTrack, cubic_bezier


def test_bezier_linear_identity():
    # handles at 1/3, 2/3 → linear ramp
    assert cubic_bezier(0.5, (1/3, 1/3), (2/3, 2/3)) == pytest.approx(0.5, abs=1e-3)
    assert cubic_bezier(0.0, (0.33, 0.33), (0.67, 0.67)) == 0.0
    assert cubic_bezier(1.0, (0.33, 0.33), (0.67, 0.67)) == 1.0


def test_bezier_ease_in_out_symmetry():
    # ease-in-out curve: symmetric around 0.5
    v1 = cubic_bezier(0.25, (0.42, 0.0), (0.58, 1.0))
    v2 = cubic_bezier(0.75, (0.42, 0.0), (0.58, 1.0))
    assert (v1 + v2) == pytest.approx(1.0, abs=1e-3)


def test_keyframe_track_linear():
    track = KeyframeTrack([
        Keyframe(0.0, 0.0, out_handle=(1/3, 1/3)),
        Keyframe(1.0, 10.0, in_handle=(2/3, 2/3)),
    ])
    assert track.value_at(0.0) == 0.0
    assert track.value_at(1.0) == 10.0
    assert track.value_at(0.5) == pytest.approx(5.0, abs=0.05)


def test_keyframe_track_clamps_outside():
    track = KeyframeTrack([
        Keyframe(1.0, 1.0),
        Keyframe(2.0, 2.0),
    ])
    assert track.value_at(-5.0) == 1.0
    assert track.value_at(100.0) == 2.0


def test_keyframe_track_empty():
    assert KeyframeTrack().value_at(0.5) == 0.0
