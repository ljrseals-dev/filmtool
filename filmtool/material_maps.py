"""PBR normal-map import and convention conversion helpers.

The pixel API is dependency-free. Pillow is required only for file processing.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import os
from numbers import Integral, Real
from pathlib import Path
import tempfile
from typing import Iterable, Sequence

_GREEN_SIGN = {
    "opengl": 1.0,
    "gltf": 1.0,
    "directx": -1.0,
    "unity": -1.0,
}


@dataclass(frozen=True)
class NormalMapSettings:
    """Normal-map conversion options.

    Strength scales tangent-space X/Y while retaining the decoded Z component,
    followed by normalization. 0.0 produces a flat normal in the input
    hemisphere; 1.0 preserves the decoded direction; values up to 2.0
    strengthen slopes without producing non-unit vectors.
    """

    strength: float = 0.5
    source_convention: str = "opengl"
    target_convention: str = "gltf"

    def __post_init__(self) -> None:
        if isinstance(self.strength, bool) or not isinstance(self.strength, Real):
            raise ValueError("strength must be a finite number between 0.0 and 2.0")
        try:
            strength = float(self.strength)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("strength must be finite and between 0.0 and 2.0") from exc
        if not math.isfinite(strength) or not 0.0 <= strength <= 2.0:
            raise ValueError("strength must be finite and between 0.0 and 2.0")
        object.__setattr__(self, "strength", strength)

        for field_name in ("source_convention", "target_convention"):
            value = getattr(self, field_name)
            if not isinstance(value, str):
                raise ValueError(f"{field_name} must be a supported convention label")
            normalized = value.strip().lower()
            if normalized not in _GREEN_SIGN:
                raise ValueError(f"unsupported {field_name}: {value}")
            object.__setattr__(self, field_name, normalized)


def _convert_pixel(pixel: Sequence[int], settings: NormalMapSettings, flip_green: bool) -> tuple[int, ...]:
    try:
        channel_count = len(pixel)
    except TypeError as exc:
        raise ValueError("normal-map pixels must be RGB or RGBA sequences") from exc
    if channel_count not in (3, 4):
        raise ValueError("normal-map pixels must have RGB or RGBA channels")
    if any(
        isinstance(channel, bool)
        or not isinstance(channel, Integral)
        or not 0 <= channel <= 255
        for channel in pixel
    ):
        raise ValueError("normal-map channels must be integers from 0 to 255")

    # Decode and normalize first so compressed/non-unit source vectors are
    # handled consistently. A degenerate vector is treated as flat +Z.
    x, y, z = ((float(pixel[index]) / 127.5) - 1.0 for index in range(3))
    source_length = math.sqrt(x * x + y * y + z * z)
    if source_length <= 1e-12:
        x, y, z = 0.0, 0.0, 1.0
    else:
        x, y, z = x / source_length, y / source_length, z / source_length

    x *= settings.strength
    y *= settings.strength
    if settings.strength == 1.0 and source_length > 1e-12:
        # With unit strength, convention conversion is exactly a green-channel
        # inversion. Avoid a decode/re-encode pass so round trips are lossless.
        # A degenerate zero vector still falls through to the flat +Z fallback.
        rgb = (int(pixel[0]), 255 - int(pixel[1]) if flip_green else int(pixel[1]), int(pixel[2]))
        return rgb + ((int(pixel[3]),) if channel_count == 4 else ())

    if flip_green:
        y = -y

    # Keep the source Z component rather than reconstructing it from XY.
    # This avoids a discontinuity when amplified XY slopes reach the unit
    # circle. Normalize the final vector to maintain a valid tangent normal.
    length = math.sqrt(x * x + y * y + z * z)
    if length <= 1e-12:
        x, y, z = 0.0, 0.0, 1.0
    else:
        x, y, z = x / length, y / length, z / length

    rgb = tuple(
        max(0, min(255, int(round((component + 1.0) * 127.5))))
        for component in (x, y, z)
    )
    return rgb + ((int(pixel[3]),) if channel_count == 4 else ())


def convert_normal_pixels(
    pixels: Iterable[Sequence[int]], settings: NormalMapSettings
) -> list[tuple[int, ...]]:
    """Convert RGB/RGBA pixels, returning a new list and preserving alpha."""
    if not isinstance(settings, NormalMapSettings):
        raise TypeError("settings must be a NormalMapSettings instance")
    flip_green = (
        _GREEN_SIGN[settings.source_convention]
        != _GREEN_SIGN[settings.target_convention]
    )
    return [_convert_pixel(pixel, settings, flip_green) for pixel in pixels]


def process_normal_map(
    source: str | Path,
    destination: str | Path,
    settings: NormalMapSettings | None = None,
) -> Path:
    """Convert an image atomically using optional Pillow support.

    Pixels are transformed in bounded row strips to avoid constructing a
    second full-image Python pixel list. Pillow still holds decoded source and
    destination rasters in memory; this is not a constant-memory image codec.
    """
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "Pillow is required for image processing; install filmtool[materials]"
        ) from exc

    settings = settings or NormalMapSettings()
    if not isinstance(settings, NormalMapSettings):
        raise TypeError("settings must be a NormalMapSettings instance")
    source_path = Path(source).expanduser()
    destination_path = Path(destination).expanduser()
    if not source_path.is_file():
        raise FileNotFoundError(source_path)

    destination_path.parent.mkdir(parents=True, exist_ok=True)
    image_format = Image.registered_extensions().get(destination_path.suffix.lower())
    if image_format is None:
        raise ValueError(f"unsupported output image extension: {destination_path.suffix}")

    temporary_path: Path | None = None
    try:
        with Image.open(source_path) as opened:
            preserve_alpha = "A" in opened.getbands() or "transparency" in opened.info
            if opened.mode not in ("RGB", "RGBA"):
                image = opened.convert("RGBA" if preserve_alpha else "RGB")
            else:
                image = opened.copy()
            image.load()
            width, height = image.size
            if width <= 0 or height <= 0:
                raise ValueError("normal-map image dimensions must be positive")
            mode = image.mode
            if mode == "RGBA" and image_format == "JPEG":
                raise ValueError("JPEG output cannot preserve the source alpha channel")

            output = Image.new(mode, (width, height))
            flip_green = (
                _GREEN_SIGN[settings.source_convention]
                != _GREEN_SIGN[settings.target_convention]
            )
            try:
                strip_height = 32
                for top in range(0, height, strip_height):
                    bottom = min(height, top + strip_height)
                    strip = image.crop((0, top, width, bottom))
                    raw = bytearray()
                    source_bytes = strip.tobytes()
                    channel_count = len(mode)
                    for offset in range(0, len(source_bytes), channel_count):
                        pixel = source_bytes[offset:offset + channel_count]
                        raw.extend(_convert_pixel(pixel, settings, flip_green))
                    converted_strip = Image.frombytes(
                        mode, (width, bottom - top), bytes(raw)
                    )
                    output.paste(converted_strip, (0, top))
                    converted_strip.close()
                    strip.close()

                descriptor, temporary_name = tempfile.mkstemp(
                    prefix=f".{destination_path.stem}.",
                    suffix=destination_path.suffix,
                    dir=str(destination_path.parent),
                )
                os.close(descriptor)
                temporary_path = Path(temporary_name)
                output.save(temporary_path, format=image_format)
            finally:
                output.close()
                image.close()

        # Validate the completed temporary image before publishing it. The
        # replace is atomic on the destination filesystem and also supports
        # source == destination without truncating the input during decoding.
        with Image.open(temporary_path) as check:
            check.verify()
        with Image.open(temporary_path) as check:
            if check.size != (width, height) or check.mode != mode:
                raise OSError("processed image failed output dimension/mode validation")
        os.replace(temporary_path, destination_path)
        temporary_path = None
        return destination_path
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
