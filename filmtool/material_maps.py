"""PBR normal-map import and convention conversion helpers.

The core pixel transform is dependency-free. Pillow is only required by
process_normal_map(), and is exposed as an optional package extra.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Iterable, Sequence

# Tangent-space green orientation. glTF uses +Y; Unity's common convention
# is -Y. Callers can override either side explicitly for project-specific
# import pipelines.
_GREEN_SIGN = {
    "opengl": 1.0,
    "gltf": 1.0,
    "directx": -1.0,
    "unity": -1.0,
}


@dataclass(frozen=True)
class NormalMapSettings:
    """Normal-map processing options.

    strength scales tangent-space X/Y before reconstructing and normalizing Z.
    A value of 1.0 preserves the source slope; 0.5 halves its apparent strength.
    """

    strength: float = 0.5
    source_convention: str = "opengl"
    target_convention: str = "gltf"

    def __post_init__(self) -> None:
        if not math.isfinite(self.strength) or not 0.0 <= self.strength <= 2.0:
            raise ValueError("strength must be finite and between 0.0 and 2.0")
        if self.source_convention.lower() not in _GREEN_SIGN:
            raise ValueError(f"unsupported source convention: {self.source_convention}")
        if self.target_convention.lower() not in _GREEN_SIGN:
            raise ValueError(f"unsupported target convention: {self.target_convention}")


def convert_normal_pixels(
    pixels: Iterable[Sequence[int]], settings: NormalMapSettings
) -> list[tuple[int, ...]]:
    """Scale normal XY and convert green orientation, preserving optional alpha."""
    flip_green = (
        _GREEN_SIGN[settings.source_convention.lower()]
        != _GREEN_SIGN[settings.target_convention.lower()]
    )
    converted: list[tuple[int, ...]] = []
    for pixel in pixels:
        if len(pixel) not in (3, 4):
            raise ValueError("normal-map pixels must have RGB or RGBA channels")
        if any(not isinstance(channel, int) or not 0 <= channel <= 255 for channel in pixel):
            raise ValueError("normal-map channels must be integers from 0 to 255")
        x = (pixel[0] / 127.5) - 1.0
        y = (pixel[1] / 127.5) - 1.0
        z = (pixel[2] / 127.5) - 1.0
        # Reconstruct Z from the scaled XY slope. Preserve the source Z sign.
        x *= settings.strength
        y *= settings.strength
        if flip_green:
            y = -y
        z_sign = -1.0 if z < 0.0 else 1.0
        z = z_sign * math.sqrt(max(0.0, 1.0 - min(1.0, x * x + y * y)))
        length = math.sqrt(x * x + y * y + z * z) or 1.0
        rgb = tuple(
            max(0, min(255, int(round((component / length + 1.0) * 127.5))))
            for component in (x, y, z)
        )
        converted.append(rgb + ((pixel[3],) if len(pixel) == 4 else ()))
    return converted


def process_normal_map(
    source: str | Path,
    destination: str | Path,
    settings: NormalMapSettings | None = None,
) -> Path:
    """Convert an image file using Pillow, preserving RGB/RGBA mode and alpha."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "Pillow is required for image processing; install filmtool[materials]"
        ) from exc

    settings = settings or NormalMapSettings()
    source_path, destination_path = Path(source), Path(destination)
    with Image.open(source_path) as image:
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        mode = image.mode
        pixels = convert_normal_pixels(image.getdata(), settings)
        output = Image.new(mode, image.size)
        output.putdata(pixels)
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        output.save(destination_path)
    return destination_path
