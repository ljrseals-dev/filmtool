# Changelog

## 0.12.0 (unreleased)\n\n- Added an advanced offline timed-system replay for compound faults, ordered reminder guards, 60-second sensor TTL, 120-second door-open timeout, 300-second reminder escalation, and explicit 28-compartment verify/access/reconcile states. Added compound-fault fixture and regression tests. No hardware, medication dispensing, or HIL validation is implemented.\n\n- Replaced the Visual Simulation tab's 2D-only schematic with a deterministic software 3D preview: projected and depth-sorted assembly polygons, flat-shaded lighting, animated compartment disc, access lid, scenario beacon and camera-specific framing. Added dependency-free renderer regression tests. This remains an illustrative preview, not physically based rendering or hardware monitoring.\n

- Added a deterministic renderer-neutral visual simulation scene model with six synthetic scenarios, ten camera presets, illustrative material/assembly metadata, animation sampling and a pure playback clock. Added scenario, camera, playback and safety-boundary regression tests. This is not a live hardware connection, interactive renderer or generated visual output.
- Added a desktop Visual Simulation tab with a 2D device schematic, scenario/camera selection, play/pause/reset, playback speed and synthetic event timeline. Added UI transport and scenario-control regression coverage; this is not a 3D renderer or hardware monitor.


- Added the `coastal_verite_bloom` documentary-photo preset and registered `coastal-verite-bloom` playbook, including the supplied positive/negative prompts, 35mm optics, off-center composition, advisory slider ranges, offline fixture and execution-boundary regression test. The reference image is not copied into the repository; provider controls remain capability-checked and media execution remains opt-in.

- Added a renderer-aware 3D rendering-vocabulary playbook covering materials, lighting, geometry, and camera/post cues, with an offline evaluation fixture and Unreal Engine terminology/compatibility documentation. Added a seven-concept Unreal compatibility guide and eight separate semantic relevance scenarios (industrial control panel, character close-up, science-fiction environment, product visualization, documentary photography, coastal vérité, architecture, and natural landscape). Added a deterministic cue planner with eight visual-intent profiles, per-cue relevance rationale, selected/rejected/conditional recommendations, capability warnings, contradiction suppression, and inspectable prompt sections. Cue selection is selective and advisory; no renderer execution is added.

- Added a declarative procedural-material design playbook and strict, deterministic, non-executing PBR material-plan validation; no renderer or export execution is introduced.
- Added a strict local prompt-preset loader and three additional distinct presets for architectural daylight, studio product accuracy, and natural landscape morning. Packaged preset resources are validated in a clean wheel-install CI smoke test; all preset execution flags remain disabled and explicit approval remains required.

- Expanded Filmtool's existing Prompt Playbook Pro catalogue from 13 to 25 independently authored filmmaking playbooks, covering production planning, shot design, asset management, multicamera editing, color pipelines, VFX, compositing, animation, FFmpeg workflows, media analysis, and delivery QA.
- Added deterministic offline fixtures and catalog-wide construction/contract tests for all 25 playbooks.

- Added a validated OTIO-persisted mixer state model for channel strips, sends, routing DAGs, constant-power pan, mute/solo/solo-safe, and frame-addressed automation lanes.
- Added deterministic routing feedback-loop rejection and metadata round-trip tests. This is the mixer control/state foundation only; it is not yet wired into FFmpeg audio rendering or the desktop console.

## 0.11.0 (unreleased)

- Added per-frame FFmpeg evaluation for keyframed opacity, position, scale, rotation and color-grade parameters.
- Added finite-value, range, monotonic-keyframe, handle and key-count validation before generating filter expressions.
- Documented the deterministic 16-subdivision Bezier approximation and remaining animated-effect limitations.
- Added filmmaking prompt templates, five prompt disciplines and local SQLite records.
- Added prompt hygiene, evaluation fixtures, version history, rollback and defensive patch audit.
- Added schema-validated edit proposals and an opt-in desktop assistant panel.

## 0.10.0 (unreleased)

- Added opt-in BCP-47 language preferences for editing and caption workflows.
- Added an opt-in OpenAI-compatible LLM client for local model servers and
  explicitly approved HTTPS endpoints; disabled by default and advisory-only.
- Added tests for language normalization, disabled behavior, endpoint policy,
  provider success, and provider failure.

## 0.9.0 (unreleased)

- M9: separate `filmtool-ui` package and UI data contracts.
- `filmtool project add` to put media on the timeline.
- Behavior change: Whisper no longer downloads models unless allowed.

## 0.8.0 (unreleased)

- M8: CUDA scaling when a test run succeeds; fingerprint includes the filter path.
- Fixed: NVENC was reported (and renders failed) on machines without a GPU.

## 0.7.0 (unreleased)

- M7: scene detection, tracking hook, caption re-timing.
- Fixed: `file://` media references were treated as relative paths.

## 0.6.0 (unreleased)

- M5: `filmtool interchange import-fcpxml|export-fcpxml|export-edl`.

## 0.5.0 (unreleased)

- M4: dedicated audio tracks, per-clip/track/master chains, loudnorm on the mix.
- Behavior change: renders are loudness-normalized by default.

## 0.4.0 (unreleased)

- M3: per-clip opacity, transform and color grade from keyframes.
- `generate_proxies()` now includes media referenced only by the timeline.
- Workflow to build a wheel on `v*` tags.

## 0.3.0 (unreleased)

- Multi-track compositing; upper tracks are transparent in gaps.
- Dissolves use correct xfade offsets and audio crossfades, preserving duration.
- Fixed: every render chunk after the first repeated the start of the timeline.
- Project model and `filmtool project init|open|status`.
- CI on Python 3.10-3.12.
