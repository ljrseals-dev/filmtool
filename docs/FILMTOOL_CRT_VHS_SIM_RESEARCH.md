# CRT/VHS reference study and Filmtool implementation boundary

Date: 2026-12-31

## Reference revision inspected

- Repository: https://github.com/Battleroid/crt-vhs-sim
- Exact inspected commit: `73a9d70c0b647211521f81eb166233c894307df8`
- Tree: `73a9d70c0b647211521f81eb166233c894307df8`
- Inspected `README.md`, `docs/physics.md`, `sim/mech.blood`, `sim/noise.blood`, `sim/dsp.blood`, `sim/audio.blood`, `sim/tube.blood`, `web/wgsl/signal.wgsl`, `web/wgsl/tube.wgsl`, and representative WGSL look shaders.
- The root `LICENSE` path returned 404 and the repository tree contains no license file. Public availability is not permission to copy. No source, shaders, assets, presets, or generated code from this reference are copied into Filmtool.

## Source concepts and limits

The reference describes a connected chain: camera encoding, composite signal, cable, recording electronics, magnetic tape/head interaction, transport mechanics, playback recovery, television circuits, electron beam, shadow mask, phosphor/glass and audio.

Its physics document distinguishes detailed models from approximations. Examples described include transmission-line R/L/G/C behavior, luma FM and color-under recording, layered magnetic hysteresis, head geometry and spacing, servo/tape transport, dropout compensation, beam/deflection, mask heating and phosphor decay. Those claims belong to the reference; Filmtool does not reproduce those solvers.

The README identifies Blood and WebGPU as its implementation technologies. Filmtool remains on its existing Python/FFmpeg renderer path. No WebGPU, CUDA, Vulkan, or hardware acceleration claim is made by this increment.

## Filmtool implementation

The current increment extends the existing version-1 `AnalogVideoSettings` clip metadata schema and FFmpeg graph. It adds bounded controls for:

- Tape wear and cumulative copy generation.
- Tracking error / line displacement approximation.
- Deterministic pseudo-periodic dropout bands.
- Head-switching band approximation.
- Time-base wobble approximation.
- Three VHS-oriented presets: `vhs_consumer`, `vhs_worn`, and `vhs_ep_lp`.

Generation loss uses a compounded retained-quality curve:

`loss(g) = 1 - (1 - 0.075)^g`

where `g` is the bounded integer copy generation. The curve increases modeled bandwidth loss and instability nonlinearly. It is a deliberately simple image-domain approximation, not a magnetic hysteresis or tape-copy signal model.

The FFmpeg filters are applied in the existing clip-local graph before track compositing and before the display stage. CRT curvature, vignette and scanline treatment remain in the post-downscale display stage. Audio routing and OTIO timeline structure are unchanged.

## Honest capability classification

| Behavior | Filmtool status |
|---|---|
| Seeded luma/chroma noise | Implemented FFmpeg approximation |
| Chroma displacement/bleed | Implemented FFmpeg approximation |
| Tape generation degradation | Implemented nonlinear image-domain approximation |
| Tracking/flagging | Implemented wave/line approximation |
| Dropouts | Implemented deterministic periodic band approximation |
| Head switching | Implemented bottom-band approximation |
| Time-base instability | Implemented wave distortion approximation |
| Magnetic hysteresis / coercivity | Not implemented |
| Physical head field, gap, azimuth, spacing | Not implemented |
| Capstan/drum servo, tape tension/stretch | Not implemented |
| True NTSC/PAL quadrature encoder/decoder and sync/burst recovery | Not implemented |
| Electron beam, yoke, shadow-mask physics | Not implemented |
| Phosphor persistence/burn and glass reflections | Not implemented |
| Audio tape / Hi-Fi FM degradation | Not implemented |
| Digital camcorder sensor and DV codec pipeline | Not implemented |

## Verification

The new tests cover parameter bounds, legacy schema compatibility, deterministic filter compilation, monotonic copy-generation loss, and integration into the existing FFmpeg graph. Writing these tests does not establish that they pass.

- Local compile/test execution: NOT RUN in the GitHub-authoring environment.
- GitHub Actions on the final PR head: pending; record exact workflow run IDs and conclusions before describing verification as passed.
- Rendered visual QA and performance benchmark: NOT RUN.
- No new dependency was introduced.
