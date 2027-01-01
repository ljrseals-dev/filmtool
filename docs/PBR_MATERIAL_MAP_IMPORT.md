# PBR material-map import

Filmtool's material-map helper is an optional, local image-processing layer for
PBR texture sets, including externally supplied libraries such as FrameBoost.
It does not modify, redistribute, or depend on FrameBoost itself, and it does
not claim to parse a proprietary material-library container.

## Normal-map processing

Install image support with `pip install "filmtool[materials]"`. Then:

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
Y, and `directx` and `unity` for negative tangent-space Y. Because engines and
asset pipelines can override defaults, both source and target are explicit.
No channel is flipped unless the selected conventions differ.

Strength is finite and constrained to 0.0–2.0. A value of 1.0 retains the
original XY slope; 0.5 halves it. The transform reconstructs and normalizes Z
after scaling XY. RGB and RGBA inputs are supported, and alpha is preserved.

## Validation and limitations

The dependency-free `convert_normal_pixels` function can be used and tested
without Pillow. File processing requires the optional Pillow extra. The helper
does not infer a texture's convention from pixels or metadata; callers must
supply it. Review the material's target engine/import settings and inspect
representative renders before bulk conversion. DXR is DirectX Raytracing, not
CUDA; this texture utility does not implement or claim to accelerate ray tracing.
