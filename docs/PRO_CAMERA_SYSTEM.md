# Professional camera and cinematography subsystem

## Scope and truthful capability boundary

Filmtool's camera subsystem is a deterministic, offline camera metadata, optics,
rig-validation and shot-planning library. It does **not** claim to be a 3D scene
renderer, physically based lens simulator, calibrated film emulator, or visibility
solver. Shot plans and looks are declarative. A real 3D backend must separately
provide scene geometry, projection, occlusion, collision and render evidence.

## Reference data and license

The camera heritage catalog is adapted from
[ljrseals-dev/video-prompt](https://github.com/ljrseals-dev/video-prompt),
source commit `500caf0d2b27bf26e9632428efc56f9cf94c942f`, file
`profiles/camera_heritage_catalog.json` (blob
`1dc12f3bddca322cb855dd1711effc70d09dbdcd`). The reference repository is MIT
licensed. The catalog is retained as data with its specification-status labels,
source IDs, approximations and unknown values intact. No PXL-2000 runtime code is
vendored. The reference license notice is preserved in
`filmtool/data/VIDEO_PROMPT_LICENSE.txt`.

## API

```python
from filmtool import (
    CameraCatalog, camera_fov, depth_of_field, build_rig,
    CameraPose, CameraPath, plan_shot, get_look_preset,
)

catalog = CameraCatalog()  # bundled JSON; no network access
cameras = catalog.cameras(medium="Digital")
fov = camera_fov("sony_venice2", 50, catalog)
dof = depth_of_field(50, 2.8, 2000, 0.03)
rig = build_rig("arri_alexa35", "LPL", lens_profile="spherical_prime")
shot = plan_shot("documentary", subject="coastal market", movement="handheld")
look = get_look_preset("coastal_verite_bloom")
```

Distances for depth-of-field calculations are millimetres. Circle of confusion is
an explicit caller-supplied assumption; the library does not silently select a
format-specific value. Film-gate and generic sensor dimensions are labeled as
approximations in the catalog. Model-dependent cameras without dimensions fail
closed for FOV.

Camera-path positions use caller-defined world units. Orientation uses normalized
quaternions in `(w, x, y, z)` order. Position interpolation is linear and
orientation uses shortest-arc SLERP; this is deterministic interpolation, not
collision-aware spline optimization.

Rig mount checks are catalog-level only. They do not prove flange depth, image
circle coverage, adapter availability, physical clearance, payload or power fit.

## Project persistence

`set_project_camera_setup(project, setup)` writes a JSON-safe setup to the
existing `project.metadata["camera_setup"]` field. Call the existing
`project.save()` method to persist it. Existing OTIO timeline data and project
schema are not modified.

## Look presets

Built-in looks include cinema verité, handheld documentary, classic 35mm,
16mm documentary, large format, anamorphic, broadcast ENG, high-speed,
natural-light documentary, shallow-depth portrait and
`coastal_verite_bloom`. Presets are composable declarative metadata, not
rendered effects. The coastal preset includes off-center thirds framing,
environmental negative space, natural handheld character, restrained bloom,
shallow-DOF intent, naturalistic color and restrained film texture.

## Validation

Run `python -m pytest tests/test_cinematography.py -q`. The tests exercise catalog
integrity, optics, invalid configurations, rig limitations, quaternion
interpolation, shot planning, preset composition and project metadata persistence.


## Virtual camera mathematics (continuation)

The virtual-camera API uses a right-handed world convention with camera-local
`+X` right, `+Y` up and `-Z` forward. Quaternions are `(w, x, y, z)`.
Projection matrices are row-major OpenGL-style matrices with normalized depth
in `[-1, 1]`.

`CameraModel` validates sensor dimensions, focal length and near/far planes.
`project_point` transforms world points into camera space and reports image
coordinates plus whether a point lies within the camera frustum. Perspective and
orthographic projection are supported. Anamorphic squeeze changes horizontal
coverage only. The viewport aspect ratio can be supplied explicitly.

`look_at_pose`, `dolly_pose` and `orbit_pose` provide deterministic camera
placement helpers. `deterministic_handheld_pose` creates seeded procedural
motion; it is a lightweight repeatable shake model, not measured physical
operator motion. Camera-path collision detection and scene occlusion remain
unavailable without a geometry backend.

OTIO clip metadata can be attached with `attach_clip_camera_setup` and read with
`read_clip_camera_setup`. This stores data under the namespaced
`clip.metadata["filmtool"]["camera_setup"]` key and does not alter clip timing.
Projects also expose `set_camera_setup` and `get_camera_setup`; use the existing
`Project.save()` call to persist metadata in the existing project JSON snapshot.
