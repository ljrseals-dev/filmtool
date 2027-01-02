# PBR Master Rendering System

**Work order:** `FILMTOOL-PBR-MASTER-RENDERING-001`

## Current capability boundary

Filmtool's authoritative media renderer is FFmpeg and its canonical timeline is OTIO. The FFmpeg renderer is a video timeline compositor, not a 3D scene renderer. This module therefore provides structured material descriptions, deterministic quality profiles, texture-resolution budgeting, renderer-capability negotiation and reusable PBR prompt generation. It does not claim to execute POM, displacement, physically based shader evaluation, global illumination or 3D reflections.

The existing `filmtool.material_maps` normal-map processing remains the pixel/file conversion implementation. Pillow remains optional through `filmtool[materials]`.

## Material schema

`PBRMaterial` describes a named material family, requested map set, base color, metallic/roughness/opacity/emissive/subsurface/height parameters and surface imperfections. Values are validated fail-closed. Supported families and maps are enumerated in `filmtool.pbr`; unknown fields are not accepted by the dataclass constructor.

Serialization is stable JSON suitable for prompt inputs and future backend adapters. A map declaration is metadata: it does not prove that an image exists, has correct dimensions, uses the expected color space, or is physically calibrated.

## Quality profiles

| Profile | Max texture size | Approx. texture budget | POM intent | Streaming intent |
|---|---:|---:|---|---|
| Preview | 1K | 128 MiB | Off | Off |
| Balanced | 2K | 512 MiB | On, if supported | On, if supported |
| Cinematic | 4K | 2 GiB | On, if supported | On, if supported |
| Master | 8K | 4 GiB | On, if supported | On, if supported |

These are planning defaults, not measured hardware limits. Texture allocation estimates a full mip chain at a configurable uncompressed bytes-per-pixel value. Real compressed formats, residency, driver overhead and renderer allocations differ. Screen-space demand and the profile cap constrain the selected size.

## Renderer capability negotiation

`RendererCapabilities` defaults every feature to unsupported. An adapter must supply explicit verified capability flags before a feature is reported as enabled. Unsupported requested features are listed separately; no prompt phrase or profile setting is treated as proof of executable support.

## Prompt Playbook

`build_pbr_prompt` composes a scene description, the reusable `photorealistic_pbr_master` language, serialized material specifications, quality profile and an explicit renderer-capability boundary. Inputs are treated as data. The function does not contact a model provider, inspect footage, render, export, or modify a project.

## Visual acceptance

A future 3D backend can use this contract to build matched before/after fixtures. Camera, lens, exposure, lighting, environment, geometry, composition and resolution must remain fixed. Capture renderer version, hardware, feature flags, texture residency, render time, peak memory and frame-time distribution. No visual or performance comparison is claimed by this prompt/schema milestone.

## Limitations

- No 3D rendering backend is integrated or validated.
- POM, stochastic POM, micro-displacement, micro-shadowing, stochastic sampling, IBL, GI, reflection probes and ACES are capability descriptors only until an adapter proves them.
- Texture budget is a deterministic estimate, not a GPU memory query.
- Material maps are declarations, not generated or verified assets.
- Real image comparisons and GPU benchmarks are NOT RUN.
