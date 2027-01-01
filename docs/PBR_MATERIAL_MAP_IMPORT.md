# PBR material-map import

Filmtool provides an optional, local image-processing layer for PBR texture
maps, including externally supplied libraries such as FrameBoost. It does not
modify, redistribute, or depend on FrameBoost itself, and it does not claim to
parse a proprietary material-library container.

## Normal-map processing

Install image support with `pip install "filmtool[materials]"`:

```python
from filmtool.material_maps import NormalMapSettings, process_normal_map

process_normal_map(
    "textures/normal.png",
    "project/materials/normal-gltf.png",
    NormalMapSettings(
        strength=0.5,
        source_convention="unity",
        target_convention="gltf",
    ),
)
```

Supported convention labels are `opengl` and `gltf` for positive tangent-space
Y, and `directx` and `unity` for negative tangent-space Y. These are explicit
labels, not universal engine defaults: project import settings can override
them. Confirm the source and target settings for each texture set before
conversion. Filmtool does not infer conventions from pixel values.

Strength is finite and constrained to 0.0–2.0. The implementation decodes and
normalizes the source vector, scales tangent-space X/Y while retaining Z, then
normalizes the result. Strength 0.0 removes XY slope in the source hemisphere;
1.0 preserves the decoded direction; 0.5 reduces slope; 2.0 strengthens it.
Extreme slopes remain finite and are normalized rather than allowed to produce
invalid vectors. RGB and RGBA inputs are supported, and alpha is preserved,
including palette images with transparency.

The dependency-free `convert_normal_pixels` API returns a new list of pixels.
File processing requires the optional Pillow extra. File conversion works in
bounded row strips to avoid an additional full-image Python pixel list, but
Pillow still holds decoded source and destination rasters in memory. Output is
written to a temporary file, validated, and atomically published. JPEG output
is rejected for RGBA input rather than silently discarding alpha.

## Validation and limitations

Run `python -m pytest tests/test_material_maps.py -v` after installing
`filmtool[dev,materials]`. Representative target-engine renders are still
required to visually validate the imported maps. Do not bulk-convert FrameBoost
assets without verified source conventions and explicit approval.

DXR is DirectX Raytracing, not CUDA. This texture utility does not implement
ray tracing or claim to accelerate it.
