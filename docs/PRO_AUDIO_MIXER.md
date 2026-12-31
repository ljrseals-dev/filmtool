# FILMTOOL-PRO-AUDIO-MIXER-001 — implementation status

## Ground truth

- Base branch: `main`
- Base commit: `b64a6cb092df228177089f144c0be596a445097b`
- Feature branch: `filmtool/pro-audio-mixer-001`
- Pull request: #43 (draft)
- Existing renderer: OTIO timeline → FFmpeg filter_complex; existing clip/track/master AudioChain remains supported.

## Implemented in this PR

- Versioned mixer metadata persisted under `timeline.metadata["filmtool"]["mixer"]`.
- Channel strips with track binding, category, gain, stereo balance, mute, solo, solo-safe, main output route, ordered inserts, sends, and mono/stereo/5.1 channel-count declaration.
- Main-output and send routing graph validation; cycles are rejected.
- Pre-fader and post-fader sends, bus summation, submix-to-master routing in the offline FFmpeg graph.
- Static channel gain and stereo balance are applied to actual rendered audio.
- Safe insert compilation restricted to the existing audio filter allowlist.
- Constant-power pan coefficient helper, dB/linear conversion helpers.
- Frame-addressed automation lanes with OFF/READ/TOUCH/LATCH/WRITE modes, interpolation, endpoint hold, and deterministic point recording.
- Desktop Audio Mixer workspace with horizontal channel strips, vertical faders, stereo balance, mute, solo, solo-safe, reset, EQ/compressor insert shortcuts, output routing and pre/post-fader send creation. It edits the active project mixer state and persists changes to the project.
- Generated audio test added to compare decoded output RMS against a -6 dB target.
- Documentation and test coverage expanded.

## Explicit limitations / NOT VERIFIED

- UI meters, peak hold and clipping indication are not implemented.
- Mixer automation lanes are persisted/evaluable but are not yet connected to transport recording or FFmpeg export.
- DSP insert UI and tested preset/effect catalog are not implemented; rendering accepts only the pre-existing safe FFmpeg audio filter allowlist.
- Sidechain compression, expander, noise gate, de-noise, de-hum, de-click, dialogue enhancement, convolution/reverb and delay workflows are not implemented by this change.
- Stereo balance is supported; actual mono, 5.1 and arbitrary multichannel DSP/export routing are NOT VERIFIED. The channel-count declaration is not a multichannel processing implementation.
- Low-latency device playback and real-time parameter changes are NOT VERIFIED. The mixer currently affects deterministic offline FFmpeg rendering.
- Loudness measurement, true-peak verification, mastering report and broadcast compliance are NOT VERIFIED.
- Audio/video sync under mixer routing and long-duration stability are NOT VERIFIED.
- Undo/redo integration for mixer parameter edits is NOT IMPLEMENTED.
- VST3/LV2 hosting is NOT IMPLEMENTED; no plugin compatibility is claimed.
- Local tests were NOT RUN. CI must pass for the exact final PR head.

## Next acceptance gates

1. Add metering from decoded/rendered audio and a non-blocking UI update path.
2. Add EQ/compressor/limiter/reverb/delay controls and DSP fixture tests.
3. Connect automation to render-time sample/block scheduling; document the actual accuracy.
4. Implement true multichannel routing and preserve channel layouts/order through export.
5. Add loudness/true-peak analysis and FFmpeg cross-checks.
6. Integrate mixer edits with project undo/redo.
7. Add demonstration project with generated stems and measured export report.
8. Evaluate VST3/LV2 only after license/API/security review, crash isolation, and real plugin load/process acceptance.

## Acceptance honesty

The mixer now affects offline rendered audio for bound tracks, but this is an incremental implementation—not completion of the full professional mixer objective. A rendered UI alone is not acceptance. No merge until exact-head CI is green and remaining acceptance requirements are satisfied.
