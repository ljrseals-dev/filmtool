# Visual simulation and digital-twin scene model

**Work order:** FILMTOOL-AUTONOMOUS-VISUAL-SIMULATION-002

Filmtool provides a deterministic, renderer-neutral scene manifest in
`filmtool.visual_simulation`. It supplies six synthetic event scenarios,
ten camera presets, illustrative PBR-style material metadata, a small device
assembly manifest, deterministic animation tracks, and a pure playback clock.

## Quick start

```python
from filmtool.visual_simulation import build_visual_scene, sample_animation, playback_time

scene = build_visual_scene(
    scenario="environmental_warning",
    camera="three_quarter_product",
    duration=6,
)
position = playback_time(elapsed_seconds=1.5, speed=1.0,
                         duration=scene["duration_seconds"])
frame_state = sample_animation(scene, position)
print(scene["camera"], frame_state)
```

## Scenario catalogue

- `normal_operation`: acknowledgement, normal environmental observation,
  and closed enclosure.
- `environmental_warning`: synthetic threshold warning.
- `sensor_failure`: missing sensor observation.
- `offline_operation`: local simulation continues while network is marked
  unavailable.
- `mechanical_access`: synthetic enclosure open/close events.
- `unauthorized_action`: an authorization-denied event.

All event content is fixture data. It is not sourced from sensors, network
services, access-control systems, or physical equipment.

## Camera and materials

Camera presets: establishing, three-quarter product, orthographic, macro,
top-down, cutaway, exploded, orbit, tracking, and interface. Each resolves to
projection, framing, and movement metadata.

Material metadata is deliberately renderer-neutral and includes base color,
metallic, roughness, and emission values for housing, carousel, window, and
indicators. The manifest does not implement a shader, texture maps, lighting
solver, HDRI, ACES transform, depth of field, bloom, or a GPU renderer. A
consumer may map these values to a renderer only after checking its supported
capabilities.

## Animation and playback

Tracks describe carousel rotation, door-open fraction, and indicator pulse.
`sample_animation` linearly interpolates keyframes and clamps outside the
timeline. `playback_time` is a pure clock calculation supporting pause,
speeds from 0.1× to 8×, and end clamping. The desktop app now includes a
Visual Simulation tab with scenario and camera selectors, play/pause/reset,
speed selection, a timeline marker, event labels, and a Canvas-based 2D device
schematic driven by these deterministic tracks. Playback uses Tk's UI event
loop and is cancelled when the workspace closes.

## Safety and limitations

- Scene geometry and materials are illustrative, not measured device designs.
- No live sensor, access-control, network, or hardware connection exists.
- No physical action is authorized or performed.
- No medication inventory, dispensing, dose advice, or medical decision is
  represented.
- The desktop panel draws a 2D schematic; it is not a 3D viewport or PBR renderer.
- No 3D asset, animation file, or cinematic output is created.
- Renderer-backed 3D viewport integration, physically based lighting, and
  visual-quality acceptance remain future work.

Tests cover all scenarios and camera presets, interpolation, clamping, playback,
input rejection, and fixture isolation. Test execution must be reported from
CI for the exact PR head; authored tests are not execution evidence.


## Desktop software 3D preview

The Visual Simulation tab now uses `ui/filmtool_ui/scene3d.py` to project a
procedural illustrative assembly into shaded Canvas polygons. It includes a
rotating compartment disc, enclosure, display, access lid, scenario status
beacon, depth ordering, flat lighting, and camera-specific projection/framing
for establishing, product, orthographic, macro, top-down, cutaway, exploded,
orbit, tracking and interface presets. The preview is deterministic for a
given scene and playback time and uses only the existing Tkinter runtime.

This is a lightweight software 3D preview, not a physically based path tracer,
mesh authoring system, measured product model, real-time sensor display or
hardware interface. Material colours and lighting are illustrative flat-shaded
approximations; no HDRI, ray tracing, physically correct reflections, shadows,
texture maps or external DCC integration are claimed.
