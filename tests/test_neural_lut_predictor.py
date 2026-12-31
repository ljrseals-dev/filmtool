import math

import pytest

from filmtool.neural_lut_predictor import (
    CubeLUT, NeuralLutPredictor, analyze_frame, generate_lut,
)


def test_frame_analysis_is_repeatable_and_does_not_mutate_input():
    pixels = [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0], [0.2, 0.4, 0.6]]
    before = [row[:] for row in pixels]
    first = analyze_frame(pixels)
    second = analyze_frame(pixels)
    assert first == second
    assert pixels == before
    assert first.sample_count == 3
    assert first.clipping_fraction == pytest.approx(1 / 3)


def test_empty_or_invalid_pixels_rejected():
    with pytest.raises(ValueError):
        analyze_frame([])
    with pytest.raises(ValueError):
        analyze_frame([[0.0, float("nan"), 0.0]])
    with pytest.raises(ValueError):
        analyze_frame([[0.0, 1.1, 0.0]])


def test_prediction_and_lut_are_deterministic():
    predictor = NeuralLutPredictor()
    pixels = [(0.1, 0.2, 0.3), (0.7, 0.5, 0.2)]
    prediction = predictor.predict(pixels, "film-noir", 0.75)
    assert prediction.inference == "deterministic-baseline"
    lut_a = generate_lut(prediction, size=3)
    lut_b = generate_lut(prediction, size=3)
    assert lut_a.to_cube() == lut_b.to_cube()
    assert lut_a.sha256 == lut_b.sha256
    assert len(lut_a.values) == 27


def test_cube_round_trip_preserves_values_and_metadata():
    prediction = NeuralLutPredictor().predict([(0.2, 0.3, 0.4)], "warm-cinematic")
    lut = generate_lut(prediction, size=3, title="Warm Test")
    restored = CubeLUT.from_cube(lut.to_cube())
    assert restored.title == lut.title
    assert restored.size == lut.size
    assert len(restored.values) == len(lut.values)
    for actual, expected in zip(restored.values, lut.values):
        assert actual == pytest.approx(expected, abs=5.1e-7)
    assert restored.title == "Warm Test"


def test_cube_rejects_bad_dimensions_entries_and_nonfinite_values():
    with pytest.raises(ValueError):
        CubeLUT("bad", 2, ((0.0, 0.0, 0.0),))
    with pytest.raises(ValueError):
        CubeLUT.from_cube("LUT_3D_SIZE 34\n")
    with pytest.raises(ValueError):
        CubeLUT.from_cube("LUT_3D_SIZE 2\n0 0 nan\n")
    with pytest.raises(ValueError):
        CubeLUT.from_cube("LUT_3D_SIZE 2\n" + "0 0 0\n" * 7)


def test_invalid_profile_strength_and_size_rejected():
    predictor = NeuralLutPredictor()
    with pytest.raises(ValueError):
        predictor.predict([(0.1, 0.2, 0.3)], "unknown")
    with pytest.raises(ValueError):
        predictor.predict([(0.1, 0.2, 0.3)], "film-noir", math.inf)
    prediction = predictor.predict([(0.1, 0.2, 0.3)], "film-noir")
    with pytest.raises(ValueError):
        generate_lut(prediction, size=1)


def test_explicit_adapter_parameters_are_used_and_bounded():
    class Adapter:
        def predict(self, analysis, profile):
            return (0.1, 0.0, -0.1, 1.1, 0.9)

    prediction = NeuralLutPredictor(Adapter()).predict(
        [(0.2, 0.3, 0.4)], "film-noir"
    )
    assert prediction.inference == "external-adapter"
    assert prediction.parameters == (0.1, 0.0, -0.1, 1.1, 0.9)
    assert generate_lut(prediction, 2).values != generate_lut(
        NeuralLutPredictor().predict([(0.2, 0.3, 0.4)], "film-noir"), 2
    )

    class UnsafeAdapter:
        def predict(self, analysis, profile):
            return (0.0, 0.0, 0.0, 99.0, 1.0)

    with pytest.raises(ValueError):
        NeuralLutPredictor(UnsafeAdapter()).predict(
            [(0.2, 0.3, 0.4)], "film-noir"
        )
