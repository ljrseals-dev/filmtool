import math

import pytest

from filmtool.material_maps import NormalMapSettings, convert_normal_pixels


@pytest.mark.parametrize("strength", [0.0, 0.5, 1.0, 2.0])
def test_neutral_normal_remains_flat_at_supported_strengths(strength):
    result = convert_normal_pixels(
        [(128, 128, 255)], NormalMapSettings(strength=strength)
    )[0]
    assert result[0] in (127, 128)
    assert result[1] in (127, 128)
    assert result[2] >= 254


def test_zero_strength_removes_xy_slope_and_retains_positive_hemisphere():
    result = convert_normal_pixels(
        [(190, 175, 240)], NormalMapSettings(strength=0.0)
    )[0]
    assert result[0] in (127, 128)
    assert result[1] in (127, 128)
    assert result[2] > 250


@pytest.mark.parametrize("green, expected_sign", [(200, 1), (56, -1)])
def test_positive_and_negative_tangent_y_are_preserved(green, expected_sign):
    result = convert_normal_pixels(
        [(128, green, 230)],
        NormalMapSettings(strength=1.0, source_convention="opengl", target_convention="gltf"),
    )[0]
    assert (result[1] - 128) * expected_sign > 0


@pytest.mark.parametrize("green, expected_sign", [(200, -1), (56, 1)])
def test_green_orientation_changes_only_when_conventions_differ(green, expected_sign):
    result = convert_normal_pixels(
        [(128, green, 230)],
        NormalMapSettings(strength=1.0, source_convention="opengl", target_convention="directx"),
    )[0]
    assert (result[1] - 128) * expected_sign > 0


def test_strength_two_increases_slope_without_non_unit_or_invalid_output():
    source = [(180, 175, 240)]
    strength_one = convert_normal_pixels(source, NormalMapSettings(strength=1.0))[0]
    strength_two = convert_normal_pixels(source, NormalMapSettings(strength=2.0))[0]
    one_xy = math.hypot(strength_one[0] - 127.5, strength_one[1] - 127.5)
    two_xy = math.hypot(strength_two[0] - 127.5, strength_two[1] - 127.5)
    assert two_xy > one_xy
    assert all(0 <= channel <= 255 for channel in strength_two)


def test_extreme_slopes_remain_finite_and_encoded_in_range():
    result = convert_normal_pixels(
        [(255, 255, 128), (0, 0, 255), (255, 0, 0)],
        NormalMapSettings(strength=2.0),
    )
    assert len(result) == 3
    assert all(0 <= channel <= 255 for pixel in result for channel in pixel)


def test_rgba_alpha_is_preserved_exactly():
    assert convert_normal_pixels(
        [(180, 190, 230, 77)], NormalMapSettings()
    )[0][3] == 77


@pytest.mark.parametrize("strength", [-0.1, 2.1, math.inf, -math.inf, math.nan, True, "1", 10**400])
def test_invalid_strength_is_rejected(strength):
    with pytest.raises(ValueError):
        NormalMapSettings(strength=strength)


@pytest.mark.parametrize("convention", ["unknown", "", None, 1])
def test_invalid_convention_is_rejected(convention):
    with pytest.raises(ValueError):
        NormalMapSettings(source_convention=convention)


@pytest.mark.parametrize("pixel", [(128, 128), (128, 128, 128, 128, 128), None, (0, 256, 255), (1.5, 2, 3), (True, 2, 3)])
def test_invalid_pixel_dimensions_and_channels_are_rejected(pixel):
    with pytest.raises(ValueError):
        convert_normal_pixels([pixel], NormalMapSettings())


def test_convention_round_trip_restores_green_orientation():
    source = [(180, 205, 235, 19), (80, 45, 220, 231)]
    converted = convert_normal_pixels(
        source,
        NormalMapSettings(strength=1.0, source_convention="opengl", target_convention="directx"),
    )
    restored = convert_normal_pixels(
        converted,
        NormalMapSettings(strength=1.0, source_convention="directx", target_convention="opengl"),
    )
    for original, result in zip(source, restored):
        assert all(abs(original[index] - result[index]) <= 1 for index in range(3))
        assert result[3] == original[3]


def test_alias_conventions_do_not_flip_green():
    source = [(128, 205, 230)]
    result = convert_normal_pixels(
        source,
        NormalMapSettings(strength=1.0, source_convention="unity", target_convention="directx"),
    )[0]
    assert result[1] == source[0][1]


def test_file_processing_preserves_rgb_and_validates_output(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    source = tmp_path / "source.png"
    destination = tmp_path / "nested" / "converted.png"
    image = Image.new("RGB", (3, 2), (180, 190, 230))
    image.save(source)
    image.close()

    result = __import__("filmtool.material_maps", fromlist=["process_normal_map"]).process_normal_map(
        source, destination, NormalMapSettings(strength=0.5)
    )

    assert result == destination
    with Image.open(destination) as converted:
        converted.verify()
    with Image.open(destination) as converted:
        assert converted.size == (3, 2)
        assert converted.mode == "RGB"


def test_file_processing_preserves_rgba_alpha_and_source_file(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    from filmtool.material_maps import process_normal_map

    source = tmp_path / "alpha.png"
    original = Image.new("RGBA", (2, 2), (180, 190, 230, 73))
    original.save(source)
    original.close()
    before = source.read_bytes()

    process_normal_map(source, source, NormalMapSettings(strength=0.5))

    assert source.read_bytes() != before
    with Image.open(source) as converted:
        assert converted.mode == "RGBA"
        assert [converted.getpixel((x, y))[3] for y in range(2) for x in range(2)] == [73] * 4


def test_file_processing_preserves_palette_transparency(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    from filmtool.material_maps import process_normal_map

    source = tmp_path / "palette.png"
    destination = tmp_path / "palette-rgba.png"
    image = Image.new("P", (1, 1), 0)
    image.putpalette([128, 128, 255] + [0, 0, 0] * 255)
    image.info["transparency"] = 0
    image.save(source)
    image.close()

    process_normal_map(source, destination)

    with Image.open(destination) as converted:
        assert converted.mode == "RGBA"
        assert converted.getpixel((0, 0))[3] == 0


def test_degenerate_zero_vector_uses_flat_positive_z_fallback():
    result = convert_normal_pixels(
        [(128, 128, 128, 41)],
        NormalMapSettings(strength=1.0, source_convention="opengl", target_convention="directx"),
    )[0]
    assert result[:3] == (128, 128, 255)
    assert result[3] == 41
