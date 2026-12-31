# FILMTOOL-PRO-AUDIO-MIXER-001 — implementation status

## Ground truth

- Base branch: `main`
- Base commit at branch creation: `b64a6cb092df228177089f144c0be596a445097b`
- Feature branch: `filmtool/pro-audio-mixer-001`
- Existing architecture: OTIO timeline metadata, `AudioChain`, `mixing.py`, FFmpeg `amix` flattener, Tkinter desktop shell.
- Existing project persistence serializes OTIO metadata; mixer state is stored under `timeline.metadata["filmtool"]["mixer"]`.

## Implemented in this foundation slice

- Versioned mixer metadata schema.
- Channel strips with track category, source-track label, gain, pan, mute, solo, solo-safe, output route, ordered inserts, sends, and mono/stereo/5.1 channel-count declaration.
- Main-output and send routing graph validation; cycles are rejected transactionally.
- Pre-fader/post-fader send metadata.
- Constant-power stereo pan coefficient calculation.
- dB-to-linear and linear-to-dB conversion.
- Frame-addressed automation lanes with OFF/READ/TOUCH/LATCH/WRITE modes, deterministic linear interpolation, endpoint hold, and point recording/replacement.
- OTIO metadata save/load helpers with schema and topology validation.
- Unit tests for gain/pan math, routing cycles, sends, mute/solo-safe, automation, and persistence.

## Explicitly not implemented or not verified by this slice

- Mixer-state integration with the FFmpeg render graph or decoded audio samples.
- Functional desktop mixer controls.
- DSP inserts, sidechain, restoration, reverb/delay, or plugin hosting.
- Automation recording during playback or export automation.
- Sample-accurate DSP automation; current lane representation is frame-addressed and must be documented as frame-accurate only.
- Metering, LUFS/true-peak measurement, loudness normalization verification, or mastering report.
- 5.1/multichannel processing or export channel-order verification. The current channel-count field is metadata only.
- Undo/redo integration for mixer changes.
- Audio/video sync and long-duration stability acceptance.
- VST3/LV2 compatibility.
- Local execution of tests. CI must test the exact PR head before any pass claim.

## Next implementation gates

1. Connect validated mixer state to the renderer while preserving current chain behavior and audio-only timelines.
2. Add generated PCM fixtures and verify fader, pan, routing, sends, insert order, and deterministic render output by decoding exports.
3. Add loudness/true-peak measurement and FFmpeg cross-checks.
4. Add Tkinter desktop mixer bound to actual project state and existing undo/redo/session conventions.
5. Add automation transport integration and explicitly label frame/block/sample accuracy.
6. Add supported multichannel paths and channel-order tests.
7. Investigate VST3/LV2 only after host API, license, sandbox/crash-isolation, and offline review; leave disabled until a real plugin passes load/process acceptance.

## Acceptance honesty

A rendered interface is not acceptance. The mixer is not complete until rendered audio is decoded and measured, project persistence round-trips, synchronization is verified, and exact-head CI is green. Any missing evidence remains `NOT RUN` or `NOT VERIFIED`.
