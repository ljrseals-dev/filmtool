"""Non-destructive photographic references and safe SVG annotations.

This first vertical slice stores originals by content hash and keeps workspace
transforms in a JSON manifest. It does not claim general-purpose photo tracing
or browser-grade SVG rendering.
"""
from __future__ import annotations

import hashlib
import math
import json
import os
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
DEFAULT_MAX_BYTES = 100 * 1024 * 1024
SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
SVG_NS = "http://www.w3.org/2000/svg"
MAX_IMAGE_PIXELS = 40_000_000
MAX_TRACE_PIXELS = 1_000_000


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _open_validated_image(path: Path):
    """Open with Pillow, enforce pixel limits before decoding pixel data."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("image operations require the optional 'materials' extra (Pillow)") from exc
    image = Image.open(path)
    try:
        if image.width <= 0 or image.height <= 0 or image.width * image.height > MAX_IMAGE_PIXELS:
            raise ValueError("image exceeds the configured pixel safety limit")
        image.load()
        return image
    except Exception:
        image.close()
        raise



def _solve_projective_coefficients(points: list[tuple[float, float]]) -> tuple[float, ...]:
    """Return Pillow output-to-input perspective coefficients for 4 point pairs."""
    source = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    matrix = []
    for (x, y), (u, v) in zip(points, source):
        matrix.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y, u])
        matrix.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y, v])
    for column in range(8):
        pivot = max(range(column, 8), key=lambda row: abs(matrix[row][column]))
        if abs(matrix[pivot][column]) < 1e-10:
            raise ValueError("perspective quadrilateral is degenerate")
        matrix[column], matrix[pivot] = matrix[pivot], matrix[column]
        divisor = matrix[column][column]
        matrix[column] = [value / divisor for value in matrix[column]]
        for row in range(8):
            if row == column:
                continue
            factor = matrix[row][column]
            matrix[row] = [value - factor * pivot_value
                           for value, pivot_value in zip(matrix[row], matrix[column])]
    return tuple(matrix[row][8] for row in range(8))


def _warp_perspective(layer, quad: list[list[float]]):
    """Warp a layer to its normalized destination quadrilateral; return image and offset."""
    from PIL import Image
    width, height = layer.size
    destination = [(point[0] * width, point[1] * height) for point in quad]
    left = math.floor(min(point[0] for point in destination))
    top = math.floor(min(point[1] for point in destination))
    right = math.ceil(max(point[0] for point in destination))
    bottom = math.ceil(max(point[1] for point in destination))
    output_width, output_height = right - left, bottom - top
    if output_width <= 0 or output_height <= 0 or output_width * output_height > MAX_IMAGE_PIXELS:
        raise ValueError("perspective output exceeds supported dimensions")
    local_points = [(x - left, y - top) for x, y in destination]
    coefficients = _solve_projective_coefficients(local_points)
    coefficients = (coefficients[0] * width, coefficients[1] * width,
                    coefficients[2] * width, coefficients[3] * height,
                    coefficients[4] * height, coefficients[5] * height,
                    coefficients[6], coefficients[7])
    transform = getattr(Image, "Transform", Image).PERSPECTIVE
    resampling = getattr(Image, "Resampling", Image).BICUBIC
    warped = layer.transform((output_width, output_height), transform, coefficients,
                             resample=resampling)
    return warped, left, top

def _atomic_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    except Exception:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


def validate_svg(source: str, *, max_chars: int = 2_000_000, max_elements: int = 50_000) -> ET.Element:
    """Parse a bounded SVG subset while rejecting active/external content."""
    if not isinstance(source, str) or not source.strip():
        raise ValueError("SVG source must be non-empty text")
    if len(source) > max_chars:
        raise ValueError("SVG exceeds the configured character limit")
    lowered = source.lower()
    if "<!doctype" in lowered or "<!entity" in lowered:
        raise ValueError("DTD and entity declarations are forbidden")
    try:
        root = ET.fromstring(source)
    except ET.ParseError as exc:
        raise ValueError(f"malformed SVG: {exc}") from exc
    if root.tag.rsplit("}", 1)[-1] != "svg":
        raise ValueError("document root must be svg")
    count = 0
    for element in root.iter():
        count += 1
        if count > max_elements:
            raise ValueError("SVG exceeds the configured element limit")
        tag = element.tag.rsplit("}", 1)[-1].lower()
        if tag in {"script", "foreignobject", "iframe", "object", "embed", "style",
                   "image", "audio", "video", "link", "animate", "animatemotion",
                   "animatetransform", "set", "discard"}:
            raise ValueError(f"unsupported active or externally-referencing SVG element: {tag}")
        if element.text and re.search(r"@import|expression\s*\(|javascript\s*:|url\s*\(", element.text, re.I):
            raise ValueError("CSS or active content in SVG text is forbidden")
        for key, value in element.attrib.items():
            name = key.rsplit("}", 1)[-1].lower()
            if name.startswith("on"):
                raise ValueError("SVG event-handler attributes are forbidden")
            if name in {"href", "src"} and value and not value.startswith("#"):
                raise ValueError("external SVG resource references are forbidden")
            if re.search(r"@import|expression\s*\(|javascript\s*:|data\s*:", value, re.I):
                raise ValueError("active or embedded SVG content is forbidden")
            if "url(" in value.lower() and not re.fullmatch(r"\s*url\(\s*#[A-Za-z0-9_.:-]+\s*\)\s*", value, re.I):
                raise ValueError("external SVG URL references are forbidden")
    return root


class ReferencePhotoWorkspace:
    """Project-local, non-destructive photo references with editable transforms."""

    def __init__(self, project_root: str | Path, *, max_bytes: int = DEFAULT_MAX_BYTES):
        self.root = Path(project_root).expanduser().resolve()
        if self.root.is_symlink():
            raise ValueError("project root must not be a symlink")
        self.directory = self.root / "references"
        self.photos = self.directory / "photos"
        self.manifest_path = self.directory / "references.json"
        self.max_bytes = max_bytes
        self.photos.mkdir(parents=True, exist_ok=True)
        if self.directory.is_symlink() or self.photos.is_symlink():
            raise ValueError("reference directories must not be symlinks")

    def _load(self) -> dict[str, Any]:
        if not self.manifest_path.exists():
            return {"schema_version": SCHEMA_VERSION, "references": {}}
        if self.manifest_path.is_symlink():
            raise ValueError("reference manifest must not be a symlink")
        data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION or not isinstance(data.get("references"), dict):
            raise ValueError("unsupported or malformed reference manifest")
        return data

    def _save(self, data: dict[str, Any]) -> None:
        _atomic_json(self.manifest_path, data)

    def import_photo(self, source: str | Path, *, label: str | None = None) -> dict[str, Any]:
        source_path = Path(source).expanduser()
        if source_path.is_symlink() or not source_path.is_file():
            raise ValueError("source must be a regular, non-symlink file")
        if source_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError("unsupported reference image extension")
        size = source_path.stat().st_size
        if size <= 0 or size > self.max_bytes:
            raise ValueError("reference image size is outside configured limits")
        digest = _sha256(source_path)
        suffix = source_path.suffix.lower()
        stored_name = f"{digest}{suffix}"
        destination = self.photos / stored_name
        if destination.exists() and destination.is_symlink():
            raise ValueError("stored reference path must not be a symlink")
        if not destination.exists():
            with source_path.open("rb") as src, destination.open("xb") as dst:
                shutil.copyfileobj(src, dst)
                dst.flush()
                os.fsync(dst.fileno())
        reference_id = digest[:24]
        data = self._load()
        entry = data["references"].get(reference_id)
        if entry is None:
            entry = {
                "id": reference_id,
                "label": label or source_path.stem,
                "original_name": source_path.name,
                "stored_path": str(Path("references") / "photos" / stored_name),
                "sha256": digest,
                "size_bytes": size,
                "transform": {"x": 0.0, "y": 0.0, "scale": 1.0, "rotation_degrees": 0.0, "opacity": 1.0, "crop": None, "perspective_quad": None},
                "provenance": {"source_name": source_path.name, "content_sha256": digest},
            }
            data["references"][reference_id] = entry
            self._save(data)
        return dict(entry)

    def _stored_photo_path(self, reference_id: str) -> Path:
        entry = self._load()["references"].get(reference_id)
        if not isinstance(entry, dict):
            raise KeyError(reference_id)
        stored = entry.get("stored_path")
        if not isinstance(stored, str):
            raise ValueError("stored reference path is malformed")
        candidate = self.root / stored
        if candidate.is_symlink():
            raise ValueError("stored reference path must not be a symlink")
        path = candidate.resolve()
        if not path.is_relative_to(self.photos.resolve()) or not path.is_file():
            raise ValueError("stored reference path is missing or unsafe")
        return path

    def inspect_photo(self, reference_id: str) -> dict[str, Any]:
        """Decode and report image dimensions/format using optional Pillow."""
        path = self._stored_photo_path(reference_id)
        with _open_validated_image(path) as image:
            return {"id": reference_id, "format": image.format, "mode": image.mode,
                    "width": image.width, "height": image.height}

    def sample_palette(self, reference_id: str, *, colors: int = 8) -> list[dict[str, Any]]:
        """Return a deterministic dominant-color palette using optional Pillow."""
        if not 1 <= colors <= 32:
            raise ValueError("colors must be between 1 and 32")
        path = self._stored_photo_path(reference_id)
        with _open_validated_image(path) as source:
            image = source.convert("RGB")
            image.thumbnail((256, 256))
            quantized = image.quantize(colors=colors)
            palette = quantized.getpalette()
            counts = sorted(quantized.getcolors(maxcolors=256 * 256) or [], reverse=True)
            return [
                {"rgb": palette[index * 3:index * 3 + 3],
                 "hex": "#{:02x}{:02x}{:02x}".format(*palette[index * 3:index * 3 + 3]),
                 "pixels": count}
                for count, index in counts if index * 3 + 2 < len(palette)
            ]

    def trace_silhouette(self, reference_id: str, destination: str | Path, *,
                         threshold: int = 128, max_width: int = 512,
                         foreground: str = "#111111") -> Path:
        """Create an editable row-run SVG silhouette approximation, not a contour fit."""
        if not 0 <= threshold <= 255 or not 16 <= max_width <= 2048:
            raise ValueError("threshold or max_width outside supported range")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", foreground):
            raise ValueError("foreground must be a six-digit hex color")
        path = self._stored_photo_path(reference_id)
        try:
            from PIL import Image
        except ImportError as exc:
            raise RuntimeError("silhouette tracing requires the optional 'materials' extra (Pillow)") from exc
        with _open_validated_image(path) as source:
            scale = min(1.0, max_width / source.width,
                        math.sqrt(MAX_TRACE_PIXELS / (source.width * source.height)))
            width = max(1, round(source.width * scale))
            height = max(1, round(source.height * scale))
            rgba = source.convert("RGBA")
            background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            gray = Image.alpha_composite(background, rgba).convert("L").resize((width, height))
            pixels = gray.load()
            commands = []
            for y in range(height):
                x = 0
                while x < width:
                    if pixels[x, y] < threshold:
                        start = x
                        while x < width and pixels[x, y] < threshold:
                            x += 1
                        commands.append(f"M{start} {y}h{x-start}v1h-{x-start}z")
                        if len(commands) > 100_000:
                            raise ValueError("trace complexity exceeds 100000 path segments")
                    else:
                        x += 1
            if len(commands) > 100_000:
                raise ValueError("trace complexity exceeds 100000 path segments")
            svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
                   f'width="{width}" height="{height}"><path fill="{foreground}" '
                   f'd="{"".join(commands)}"/></svg>')
        return self.create_svg_annotation(reference_id, svg, destination)

    def render_canvas(self, destination: str | Path, *, width: int, height: int,
                      reference_ids: list[str] | None = None,
                      background: tuple[int, int, int, int] = (0, 0, 0, 0)) -> Path:
        """Composite transformed reference photos into a PNG preview.

        x/y are canvas-space top-left coordinates in pixels. Scale is relative
        to the source crop; rotation is clockwise in degrees. Originals and
        manifest transforms are not modified. Rendering requires Pillow.
        """
        if type(width) is not int or type(height) is not int or not (1 <= width <= 8192 and 1 <= height <= 8192):
            raise ValueError("canvas dimensions must be integers from 1 to 8192")
        if width * height > MAX_IMAGE_PIXELS:
            raise ValueError("canvas exceeds the pixel safety limit")
        if (not isinstance(background, tuple) or len(background) != 4 or
                any(type(channel) is not int or not 0 <= channel <= 255 for channel in background)):
            raise ValueError("background must be an RGBA tuple of four byte values")
        try:
            from PIL import Image
        except ImportError as exc:
            raise RuntimeError("canvas rendering requires the optional 'materials' extra (Pillow)") from exc
        manifest = self._load()["references"]
        selected = list(manifest) if reference_ids is None else list(reference_ids)
        if len(selected) > 256 or len(set(selected)) != len(selected):
            raise ValueError("canvas accepts at most 256 unique reference IDs")
        canvas = Image.new("RGBA", (width, height), background)
        for reference_id in selected:
            entry = manifest.get(reference_id)
            if not isinstance(entry, dict):
                raise KeyError(reference_id)
            transform = entry.get("transform")
            if not isinstance(transform, dict):
                raise ValueError("reference transform metadata is malformed")
            image_path = self._stored_photo_path(reference_id)
            with _open_validated_image(image_path) as source:
                layer = source.convert("RGBA")
            crop = transform.get("crop")
            if crop is not None:
                if (not isinstance(crop, list) or len(crop) != 4 or
                        any(type(v) not in (int, float) or not math.isfinite(v) for v in crop)):
                    raise ValueError("reference crop metadata is malformed")
                cx, cy, cw, ch = crop
                if cx < 0 or cy < 0 or cw <= 0 or ch <= 0 or cx + cw > 1 or cy + ch > 1:
                    raise ValueError("reference crop metadata is outside normalized bounds")
                left, top = round(cx * layer.width), round(cy * layer.height)
                right, bottom = round((cx + cw) * layer.width), round((cy + ch) * layer.height)
                layer = layer.crop((left, top, max(left + 1, right), max(top + 1, bottom)))
            scale = transform.get("scale", 1.0)
            opacity = transform.get("opacity", 1.0)
            rotation = transform.get("rotation_degrees", 0.0)
            x, y = transform.get("x", 0.0), transform.get("y", 0.0)
            values = (scale, opacity, rotation, x, y)
            if any(type(v) not in (int, float) or not math.isfinite(v) for v in values):
                raise ValueError("reference transform contains non-finite values")
            if not 0.001 <= scale <= 1000 or not 0 <= opacity <= 1:
                raise ValueError("reference scale or opacity is outside supported bounds")
            new_width, new_height = max(1, round(layer.width * scale)), max(1, round(layer.height * scale))
            if new_width * new_height > MAX_IMAGE_PIXELS:
                raise ValueError("transformed reference exceeds the pixel safety limit")
            if (new_width, new_height) != layer.size:
                layer = layer.resize((new_width, new_height), getattr(Image, "Resampling", Image).LANCZOS)
            if rotation % 360:
                layer = layer.rotate(-rotation, resample=getattr(Image, "Resampling", Image).BICUBIC, expand=True)
            if layer.width * layer.height > MAX_IMAGE_PIXELS:
                raise ValueError("rotated reference exceeds the pixel safety limit")
            perspective_quad = transform.get("perspective_quad")
            if perspective_quad is not None:
                if (not isinstance(perspective_quad, list) or len(perspective_quad) != 4 or
                        any(not isinstance(point, list) or len(point) != 2 or
                            any(type(value) not in (int, float) or not math.isfinite(value)
                                or not -2 <= value <= 3 for value in point)
                            for point in perspective_quad)):
                    raise ValueError("perspective quadrilateral metadata is malformed")
                points = [(point[0], point[1]) for point in perspective_quad]
                crosses = []
                for index in range(4):
                    ax, ay = points[index]
                    bx, by = points[(index + 1) % 4]
                    cx, cy = points[(index + 2) % 4]
                    crosses.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx))
                if any(abs(value) < 1e-6 for value in crosses) or not (
                    all(value > 0 for value in crosses) or all(value < 0 for value in crosses)
                ):
                    raise ValueError("perspective quadrilateral must be convex and non-degenerate")
                layer, offset_x, offset_y = _warp_perspective(layer, perspective_quad)
                x, y = x + offset_x, y + offset_y
            if opacity < 1:
                alpha = layer.getchannel("A").point(lambda value: round(value * opacity))
                layer.putalpha(alpha)
            dx, dy = round(x), round(y)
            left, top = max(0, dx), max(0, dy)
            right, bottom = min(width, dx + layer.width), min(height, dy + layer.height)
            if left >= right or top >= bottom:
                continue
            visible = layer.crop((left - dx, top - dy,
                                  right - dx, bottom - dy))
            canvas.alpha_composite(visible, dest=(left, top))
        target = Path(destination)
        if target.is_absolute() or ".." in target.parts or target.suffix.lower() != ".png":
            raise ValueError("canvas output must be a project-relative .png path")
        output = (self.root / target).resolve()
        if not output.is_relative_to(self.root) or output == self.root:
            raise ValueError("canvas output escapes project root")
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        if not output.parent.resolve().is_relative_to(self.root):
            raise ValueError("canvas output parent escapes project root")
        temporary = output.with_name(f".{output.name}.tmp")
        if temporary.exists() or temporary.is_symlink():
            raise FileExistsError(temporary)
        try:
            canvas.save(temporary, format="PNG", optimize=False)
            os.replace(temporary, output)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        return output
    def list_references(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._load()["references"].values()]

    def update_transform(self, reference_id: str, **changes: Any) -> dict[str, Any]:
        allowed = {"x", "y", "scale", "rotation_degrees", "opacity", "crop", "perspective_quad"}
        if not changes or set(changes) - allowed:
            raise ValueError("only x, y, scale, rotation_degrees, opacity, crop and perspective_quad are supported")
        data = self._load()
        if reference_id not in data["references"]:
            raise KeyError(reference_id)
        transform = data["references"][reference_id]["transform"]
        for key, value in changes.items():
            if key == "crop":
                if value is not None:
                    if not isinstance(value, (list, tuple)) or len(value) != 4 or any(type(v) not in (int, float) or not math.isfinite(v) for v in value):
                        raise ValueError("crop must be null or four finite numeric values")
                    x, y, width, height = value
                    if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > 1 or y + height > 1:
                        raise ValueError("crop must be normalized [x, y, width, height] within the image")
                transform[key] = list(value) if value is not None else None
                continue
            if key == "perspective_quad":
                if value is not None:
                    if (not isinstance(value, (list, tuple)) or len(value) != 4 or
                            any(not isinstance(point, (list, tuple)) or len(point) != 2 or
                                any(type(v) not in (int, float) or not math.isfinite(v) or not -2 <= v <= 3
                                    for v in point) for point in value)):
                        raise ValueError("perspective_quad must be null or four normalized coordinate pairs")
                    points = [(float(point[0]), float(point[1])) for point in value]
                    crosses = []
                    for index in range(4):
                        ax, ay = points[index]
                        bx, by = points[(index + 1) % 4]
                        cx, cy = points[(index + 2) % 4]
                        crosses.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx))
                    if any(abs(v) < 1e-6 for v in crosses) or not (
                        all(v > 0 for v in crosses) or all(v < 0 for v in crosses)
                    ):
                        raise ValueError("perspective_quad must be convex and non-degenerate")
                transform[key] = [list(point) for point in value] if value is not None else None
                continue
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"{key} must be a finite number")
            if key == "scale" and not 0.001 <= value <= 1000:
                raise ValueError("scale is outside the supported range")
            if key == "opacity" and not 0 <= value <= 1:
                raise ValueError("opacity must be between 0 and 1")
            transform[key] = float(value)
        self._save(data)
        return dict(data["references"][reference_id])

    def create_svg_annotation(self, reference_id: str, svg_source: str, destination: str | Path) -> Path:
        data = self._load()
        if reference_id not in data["references"]:
            raise KeyError(reference_id)
        validate_svg(svg_source)
        target = Path(destination)
        if target.is_absolute() or ".." in target.parts:
            raise ValueError("annotation destination must be project-relative")
        output = (self.root / target).resolve()
        if not output.is_relative_to(self.root):
            raise ValueError("annotation destination escapes project root")
        if output.exists():
            raise FileExistsError(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(svg_source, encoding="utf-8")
        return output
