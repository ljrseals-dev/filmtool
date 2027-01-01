import math

import pytest

from filmtool.material_maps import NormalMapSettings, convert_normal_pixels


def test_default_strength_reduces_xy_slope():
    source = [(200, 180, 220)]
    full = convert_normal_pixels(source, NormalMapSettings(strength=1.0))
    reduced = convert_normal_pixels(source, NormalMapSettings(strength=0.5))
    assert abs(reduced[0][0] - 128) < abs(full[0][0] - 128)
    assert abs(reduced[0][1] - 128) < abs(full[0][1] - 128)


def test_green_channel_flips_between_opengl_and_directx():
    source = [(128, 200, 220)]
    result = convert_normal_pixels(
        source,
        NormalMapSettings(strength=1.0, source_convention="opengl", target_convention="directx"),
    )
    assert result[0][1] < 128


def test_gltf_and_opengl_share_positive_y_convention():
    source = [(128, 200, 220)]
    result = convert_normal_pixels(
        source,
        NormalMapSettings(strength=1.0, source_convention="opengl", target_convention="gltf"),
    )
    assert result[0][1] == source[0][1]


def test_unity_and_directx_share_negative_y_convention():
    source = [(128, 200, 220)]
    result = convert_normal_pixels(
        source,
        NormalMapSettings(strength=1.0, source_convention="unity", target_convention="directx"),
    )
    assert result[0][1] == source[0][1]


def test_rgba_alpha_is_preserved():
    assert convert_normal_pixels([(180, 190, 230, 77)], NormalMapSettings())[0][3] == 77


@pytest.mark.parametrize("strength", [-0.1, 2.1, math.inf, math.nan])
def test_invalid_strength_is_rejected(strength):
    with pytest.raises(ValueError):
        NormalMapSettings(strength=strength)


def test_unknown_convention_is_rejected():
    with pytest.raises(ValueError):
        NormalMapSettings(source_convention="unknown")


def test_invalid_pixel_shape_is_rejected():
    with pytest.raises(ValueError):
        convert_normal_pixels([(128, 128)], NormalMapSettings())


def test_out_of_range_channel_is_rejected():
    with pytest.raises(ValueError):
        convert_normal_pixels([(0, 256, 255)], NormalMapSettings())
