# FTLC — Filmtool Scene Compiler

FTLC is the native C++20 scene compiler frontend for Filmtool. The first
milestone compiles a deliberately small, typed scene language into a stable
textual FTLIR representation. It does not replace the renderer, run arbitrary
code, load plugins, or execute external commands.

## Build

Configure and build the native targets with CMake:

```sh
cmake -S . -B build -DFILMTOOL_ENABLE_SANITIZERS=ON
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

The compiler executable is `ftlc`.

## Commands

```sh
ftlc validate shot.ftl
ftlc inspect shot.ftl
ftlc build shot.ftl --out shot.ftlir
```

The output digest is SHA-256 over the exact canonical FTLIR bytes. Builds are
deterministic for the same source values and compiler version-independent
because the initial IR serializer uses the classic locale and fixed precision.

## Language v1

The grammar is intentionally constrained: one `scene` block, numeric values,
known properties, braces, semicolons, and `#` or `//` comments. Duplicate,
unknown, malformed, non-finite, out-of-range, and runtime-invalid properties
are rejected with source locations. Omitted properties retain the validated
native scene defaults.

```text
scene {
    width 1920;
    height 1080;
    seed 20270101;
    camera {
        position 0 2 12;
        forward 0 0 -1;
        up 0 1 0;
        focal_length_mm 35;
        sensor_width_mm 54.12;
        anamorphic_squeeze 1;
    }
    light {
        direction -0.4 -0.6 -0.7;
        color 0.72 0.84 1;
        intensity 2;
        haze_density 0.3;
    }
    sphere {
        center 0 2.5 0;
        radius 2.2;
    }
}
```

## Current boundary

FTLC v1 compiles only the existing native preview scene contract
(`vfx::Scene`). It does not yet compile materials, render graphs, particle
systems, volumetric simulation graphs, shaders, GPU kernels, or timeline edits.
Those require explicit typed IR nodes, capability checks, and separate
acceptance milestones before code generation or execution is enabled.
