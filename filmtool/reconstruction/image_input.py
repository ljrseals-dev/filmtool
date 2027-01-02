"""Bounded, read-only image validation; Pillow is an optional dependency."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from .hashing import sha256_file

@dataclass(frozen=True)
class ImageInfo:
    path: str
    format: str
    width: int
    height: int
    byte_size: int
    sha256: str

def inspect_image(path: str | Path, *, max_bytes: int = 128 * 1024 * 1024,
                  max_pixels: int = 100_000_000) -> ImageInfo:
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Image validation requires the optional 'reconstruction' extra (Pillow)") from exc
    source = Path(path).expanduser().resolve(strict=True)
    if not source.is_file() or source.is_symlink():
        raise ValueError("image input must be a regular non-symlink file")
    size = source.stat().st_size
    if size <= 0 or size > max_bytes:
        raise ValueError("image byte size is outside configured limits")
    with Image.open(source) as image:
        fmt = (image.format or "").upper()
        if fmt not in {"JPEG", "PNG", "WEBP", "TIFF", "BMP"}:
            raise ValueError(f"unsupported image format: {fmt or 'unknown'}")
        width, height = image.size
        if width <= 0 or height <= 0 or width * height > max_pixels:
            raise ValueError("image dimensions are outside configured limits")
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError("animated or multi-frame images are not accepted")
        image.verify()
    # Reopen and decode fully: verify() alone does not guarantee pixel decode success.
    with Image.open(source) as image:
        image.load()
    return ImageInfo(str(source), fmt, width, height, size, sha256_file(source))
