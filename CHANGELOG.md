# Changelog

## 0.12.0 (unreleased)

- Added a validated OTIO-persisted mixer state model for channel strips, sends, routing DAGs, constant-power pan, mute/solo/solo-safe, and frame-addressed automation lanes.
- Added deterministic routing feedback-loop rejection and metadata round-trip tests. This is the mixer control/state foundation only; it is not yet wired into FFmpeg audio rendering or the desktop console.
- Added a consent-gated 1:1 biometric verification subsystem with encrypted SQLite templates, configurable match/review thresholds, synthetic-evidence separation, tamper-evident provenance, optional Ed25519 checkpoints, and a metadata-only Prompt Playbook companion. No 1:N identification or surveillance is implemented; production extractor validation and key-management operations remain deployment responsibilities.
- Bound each enrollment to its exact provider ID/version and reject provider drift before decryption or comparison; require timezone-aware capture timestamps and cover both controls with regression tests.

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
