# FILMTOOL-NTSCRT-LEARNING-002 — baseline reconciliation

Date: 2026-12-31

## Ground truth
- Repository: `ljrseals-dev/filmtool`
- Default branch: `main`
- Exact base SHA: `be82ccae6073bb8fdb92b7044fd2fb9389d857bd`
- Working branch: `filmtool/ntscrt-learning-effects`, created directly from the base SHA.
- Existing relevant PR inventory: the repository-wide PR search returned historical closed PRs, including merged rendering/effect/keyframe/UI work (#12, #13, #40, #43, #46) and recent video/motion additions (#47–#53). No open PRs were returned by the repository's open-PR query. This work must build on main, not those historical branch stacks.

## Existing contracts and implementation
- OTIO is canonical; clip metadata stores non-destructive effects.
- `filmtool/effects.py` validates existing transform/color effects and keyframes.
- `filmtool/flattener.py` builds FFmpeg graphs; audio is assembled independently and mixed after video compositing.
- `filmtool/keyframes.py` evaluates cubic-Bezier tracks; FFmpeg expressions approximate Bezier curves with 16 deterministic subdivisions.
- Render manager uses timeline-derived content addressing and resumable parts.
- CI workflow `.github/workflows/ci.yml` runs Python 3.10/3.11/3.12, compileall, pytest, UI smoke tests, CLI render smoke test, package build and optional Whisper import.
- Existing GPU path is limited and capability-probed. No new GPU backend is assumed.

## NTSCRT source and licensing review
- Reference commit inspected: `finnmckenty/NTSCRT@47c7bad61e67e8d0f32882ddd33e8f1117a1ead5`.
- Source/documentation reviewed: README.md, DEVELOPMENT.md, OFX/README.md, port/README.md, windows-port-plan.md, THIRD_PARTY_NOTICES.md, `Sources/CrtApp/Timeline.swift`, `Sources/CrtApp/CLI/MCPServer.swift`, and `Sources/CrtApp/CLI/CLIHelp.swift`.
- Pipeline concepts: digital codec/capture → NTSC composite signal → downscale → VHS/VCR → TV glitch → CRT shader/display. The project describes simulated rather than physically exact gear.
- NTSCRT's own code at the inspected commit is GPL-3.0-or-later; its notice says releases through 0.31.0 were MIT. Third-party components have separate licenses, including ntsc-rs (MIT OR ISC OR Apache-2.0), librashader (MPL-2.0), and individual RetroArch shaders with varying licenses.
- Source-level findings: `Timeline.swift` uses whole-state keyframe snapshots with normalized clip-relative time, segment easing (linear/ease-in/ease-out/ease-in-out/hold), and descriptor-aware interpolation (continuous values lerp, integer values round, bool/enum/unknown values hold). `MCPServer.swift` exposes JSON-RPC tools over stdio; tools dispatch CLI child processes for preview/render/describe/looks, isolating render failures from the server. `CLIHelp.swift` confirms CLI-driven stage configuration, dry-run, frame-time preview, and save-look workflow. These are architectural references, not code to transplant.
- No NTSCRT source, shader, preset data, or third-party implementation is copied. This change uses independently authored FFmpeg filter composition and documented analog-video concepts only.
- No new runtime dependency is planned.

## Initial gap assessment
- Filmtool already has clip-level effects and deterministic keyframe evaluation, but no native analog-video effect schema or analog signal stage.
- NTSCRT's full NTSC/VCR/CRT simulation, temporal tape-surface state, video feedback, codec/datamosh pipeline, shader runtime, and MCP operations are outside the current Filmtool implementation and are not represented as complete by this increment.
- The first increment targets a bounded, deterministic FFmpeg-compatible NTSC/composite/CRT-inspired filter model with a versioned clip-metadata schema and portable built-in presets. VHS mechanics, physically accurate signal reconstruction, advanced temporal persistence, UI controls and MCP are separate follow-up work.

## Verification baseline
- This baseline is repository/documentation inspection, not a local test run.
- Local build/test commands: NOT RUN at baseline.
- Exact-head GitHub Actions status must be checked after implementation.
