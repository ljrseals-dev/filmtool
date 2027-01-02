# SVG reference-photo workspace

Work order: `FILMTOOL-SVG-REFERENCE-PHOTO-SUPER-001`

This first implementation slice adds a project-local, non-destructive reference
photo store and a conservative SVG annotation validator. Originals are copied
under `references/photos/<sha256>.<extension>`; workspace transforms and
provenance metadata are persisted separately in `references/references.json`.
The original bytes are never rewritten by transform updates.

## Current capability

- Import and content-address PNG, JPEG, WebP, TIFF and BMP files by extension.
- Enforce a configurable byte-size ceiling.
- Persist label, original filename, SHA-256, stored path and editable transform
  metadata (position, scale, rotation, opacity and crop).
- Create project-relative editable SVG annotation documents.
- Composite transformed reference photos into a transparent or solid RGBA PNG canvas, preserving originals and manifest transforms.
- Inspect decoded image dimensions, format and color mode (optional Pillow).
- Extract a bounded dominant-color palette (optional Pillow).
- Generate an editable row-run silhouette SVG approximation with threshold and width controls (optional Pillow).
- Reject DTD/entity declarations, active SVG elements, event handlers and
  external resource URLs in annotation SVG.

## Explicit limitations

The canvas compositor is a headless raster preview API, not yet an interactive
visual editor. It applies crop, scale, clockwise rotation, opacity and x/y
placement in explicit layer order, with bounded dimensions and no silent output
overwrite. It does not yet provide EXIF inspection, color sampling,
photo registration system, semantic vector tracer, SVG rasterizer or cinematic
image-effects engine. Image import is extension- and size-gated; actual format
validation occurs only when the optional Pillow-backed inspection, palette or
tracing operation is used. Pixel dimensions are checked before pixel decoding. Silhouette processing
is capped at one million working pixels and one hundred thousand row runs.
Silhouette output is a thresholded row-run approximation, not contour fitting.

## svgpp2 evaluation

Candidate: https://github.com/ljrseals-dev/svgpp2
Inspected main commit: `48660e7f092be58f7b8e9f699f35a92a43ac6e32`
Declared license: BSL-1.0. Its README advertises a C++17 header-only DOM,
CSS query API, sprite/SMIL-lite animation, and a software rasterizer limited
to rect/circle/path in its feature matrix. This repository has a C++20 native
core and Python package. No native binding or compatible adapter has been
verified, so svgpp2 is not vendored or enabled by this change.

## Security and provenance

SVG is treated as untrusted text. The validator rejects active elements,
CSS/style blocks, embedded image/media, event handlers and external resource
references. This is a deliberately restricted SVG subset, not a complete SVG
security certification or a substitute for process isolation. SHA-256
records byte identity, not authorship, rights, authenticity or factual truth. Imported media remains
subject to applicable rights and licensing review.

## Validation

The module tests cover byte preservation, manifest transforms, canvas compositing,
alpha handling, bounded imports,
SVG active-content rejection, transparent-pixel silhouette handling and
project-relative annotation paths. GitHub Actions is the authoritative CI
record; local test execution must be reported separately.

## Python API

```python
from filmtool import ReferencePhotoWorkspace

workspace = ReferencePhotoWorkspace("./my-film")
photo = workspace.import_photo("./stills/location-reference.jpg", label="Coastal location")
workspace.update_transform(photo["id"], x=120, y=80, scale=0.75, opacity=0.9)
preview = workspace.render_canvas(
    "previews/location-board.png", width=1920, height=1080,
    background=(24, 24, 28, 255),
)
```

Install the optional image dependency with `pip install -e '.[materials]'`.
The renderer exports PNG only, refuses to overwrite existing files, and clips
layers to the canvas bounds. Coordinates are pixel-based; negative positions
are allowed for intentional off-canvas placement.
