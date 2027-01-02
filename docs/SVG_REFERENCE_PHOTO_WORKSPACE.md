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
  metadata (position, scale, rotation, opacity, crop and optional perspective quadrilateral).
- Create project-relative editable SVG annotation documents.
- Composite transformed reference photos into a transparent or solid RGBA PNG canvas, preserving originals and manifest transforms.
- Inspect decoded image dimensions, format and color mode (optional Pillow).
- Extract a bounded dominant-color palette (optional Pillow).
- Generate an editable row-run silhouette SVG approximation with threshold and width controls (optional Pillow).
- Reject DTD/entity declarations, active SVG elements, event handlers and
  external resource URLs in annotation SVG.

## Explicit limitations

The package API includes a headless raster compositor. The optional Tkinter desktop shell now adds a Reference Photos tab with project-bound import, layer selection, drag-to-position, numeric x/y/scale/rotation/opacity controls, centering, live PNG preview and explicit PNG export. The desktop shell is installed separately with `pip install -e ./ui`; Pillow improves preview scaling but is not required for the core board (Tk's PNG loader is used when Pillow is absent). The compositor applies crop, scale, clockwise rotation, opacity and x/y placement in explicit layer order, with bounded dimensions and no silent output overwrite. It does not yet provide EXIF inspection, color sampling,
photo registration system, semantic vector tracer, SVG rasterizer or cinematic
image-effects engine. Image import is extension- and size-gated; actual format
validation occurs only when the optional Pillow-backed inspection, palette or
tracing operation is used. Pixel dimensions are checked before pixel decoding. Silhouette processing
is capped at one million working pixels and one hundred thousand row runs.
Silhouette output is a thresholded row-run approximation, not contour fitting.

## Desktop reference-photo board

Open a Filmtool project, then select **Reference Photos** in the desktop
workspace. Import one or more still images; each source is stored by content
hash under the project reference directory. Select a layer to edit its
position, scale, clockwise rotation and opacity. Drag on the board to adjust
the selected layer's x/y position; use **Center selected** for a quick
placement reset. **Export board PNG** writes a 1920×1080 composite and asks
before replacing an existing export. The export is first rendered to a
project-local temporary path and published only after the copy succeeds.

The board preview is a fixed 1280×720 composition. **Snap 10 px** applies to
drag positioning. With grid snapping disabled, dragging automatically aligns
the selected layer's left/center/right and top/middle/bottom anchors to the
board edges/center and peer-layer anchors when they come within an 8-screen-pixel
tolerance. Cyan guide lines show the active alignment axes during the drag.
**Undo** and **Redo** restore transform and crop metadata.
The proportional bottom-right resize grip changes scale while preserving the
source aspect ratio. **Perspective registration** exposes four editable
normalized destination corners (P1–P4) for the selected layer. The renderer
uses a projective warp to map the source rectangle into that quadrilateral;
corner order must remain convex and non-degenerate. When a perspective quadrilateral is active, the desktop board displays four labeled draggable corner handles. Dragging a handle updates normalized destination coordinates and commits the result as one undoable metadata operation; invalid or degenerate quadrilaterals are rejected and the prior registration remains intact. Direct corner dragging is enabled only while the layer is unrotated and uncropped, because the current preview overlay does not yet invert those additional transforms; numeric P1–P4 controls remain available for those cases. Reset perspective restores
the unwarped rectangle. Perspective edits are metadata-only, undoable and
non-destructive to the imported original. This is manual four-corner
registration, not automatic feature matching, camera calibration or lens
distortion correction. Enable **Edit crop** to show the current normalized crop
and drag its bottom-right handle inward to reduce the visible crop; crop edits
are persisted to project metadata and participate in undo/redo. The crop
interaction is intentionally limited to the trailing corner because the
preview displays the already-cropped raster anchored at the layer origin; it
does not pretend to expose hidden pixels outside the current crop. Use **Reset
crop** to restore the full source image before defining a larger crop.
Automatic feature matching, camera calibration, lens distortion correction and interactive SVG annotation remain future work. The UI is a Tkinter desktop component, not a browser editor.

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
alpha handling, bounded imports, perspective-warp rendering and quadrilateral validation,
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


## Explorer thumbnail preview

The media inspector displays an existing generated thumbnail when available. Thumbnail generation remains explicit; missing files and unavailable optional Pillow support are shown as clear preview states rather than blocking asset browsing.


## Media Explorer grid

The Media workspace can switch between a searchable metadata list and a selectable three-column thumbnail grid. Grid tiles display generated thumbnails when present and a media-type fallback otherwise. Selecting a tile selects the same asset in the underlying media list and updates the inspector; the existing **Add selected to timeline** action remains the route for placing supported audio, video and image assets on the timeline. Documents remain library-only. Grid browsing does not create, rewrite or move source media.
