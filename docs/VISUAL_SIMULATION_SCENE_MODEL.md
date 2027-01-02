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
speeds from 0.1× to 8×, and end clamping. A UI must drive these pure functions
from its own transport; no wall-clock scheduler or background task is created.

## Safety and limitations

- Scene geometry and materials are illustrative, not measured device designs.
- No live sensor, access-control, network, or hardware connection exists.
- No physical action is authorized or performed.
- No medication inventory, dispensing, dose advice, or medical decision is
  represented.
- No rendered pixels, 3D asset, animation file, or cinematic output is created.
- This module is a data/animation foundation, not a complete interactive
  viewport or digital twin. Renderer integration and desktop UI wiring remain
  future work with separate acceptance evidence.

Tests cover all scenarios and camera presets, interpolation, clamping, playback,
input rejection, and fixture isolation. Test execution must be reported from
CI for the exact PR head; authored tests are not execution evidence.
