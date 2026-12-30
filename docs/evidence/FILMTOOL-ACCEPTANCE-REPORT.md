# Filmtool acceptance report

Work order: FILMTOOL-HITFILM-FULL-ACCEPTANCE-001  
Baseline: 7b12948d597bf1a62d76464a1c9e082026b5fe14  
Branch: filmtool/hitfilm-acceptance-001

## Classification rules
PASS = executed and verified. FAIL = executed and failed. BLOCKED = implementation or environment prevents execution. NOT RUN = not executed. WRITTEN — NOT COMPILED/RUN = code exists without execution evidence. Skips are never passes.

## Covered behavior
The suite adds executable checks for project persistence and recovery, checksum-based media ingestion/relinking, actual FFmpeg two-track compositing, basic effect metadata, keyframe evaluation, audio filter-chain serialization, subtitle parse/export/persistence, CPU export probing, and generated-media project render/reopen verification.

## Explicitly blocked
Advanced roll/slip/slide/rate-stretch/insert/overwrite and J/L edits; complete VFX catalogue; image-based and planar tracking; stabilization; 3D backend; advanced color science/scopes/LUTs; complete audio mix/sync; preview/export numerical parity; desktop automation; queue cancellation/progress. These are not claimed as implemented or passed.

## Execution evidence
Populate only from actual CI. Record commit SHA, workflow run IDs, Python/FFmpeg/FFprobe versions, dependency inventory, GPU capabilities, test totals, generated assets, export metadata, pixel/audio verification, logs, and SHA-256 manifest. Do not invent results.

Initial state of this report: WRITTEN — NOT COMPILED/RUN.

## Follow-up CI investigation — 2026-12-30

Run 52829828120 tested commit `6bc83a305180a9495263ba8221b574ed02ca2087` on Python 3.10, 3.11 and 3.12. Each test job reported **157 passed, 3 failed, 10 skipped**. Package and whisper-extra jobs passed. The three remaining failures were the two-track render, generated-media workflow render, and single-clip render. FFmpeg diagnostics identified the same cause: the implicit default `loudnorm` filter received valid silent audio and emitted NaN/Inf samples, causing AAC encoding to fail.

The corrupt-timeline recovery and approved relink checksum-provenance tests passed in that run. The previous relink test was corrected to assert the application's explicit-approval contract rather than expecting an ongoing mismatch after the new checksum baseline is stored.

A code correction now makes master normalization opt-in via an explicit timeline `master_chain`; silent timelines no longer receive implicit `loudnorm`. Added a regression test verifies both default silence-safe behavior and explicit normalization configuration.

Correction commits:
- `21981768507e038cbcb3599f1cf89f770eb97686` — recovery acceptance test.
- `775689ab9025b5b7e42383b1f4e12c77d6373c52` — approved relink provenance acceptance test.
- `6bc83a305180a9495263ba8221b574ed02ca2087` — expanded FFmpeg failure diagnostics.
- `a3e566a07d785a129d6930c5aca1203ddf6da1ef` — silence-safe default audio mastering.
- `fad692543cb526e74821b4d11abf2cb667f01032` — audio regression test.

Run 52837330417 was queued for commit `a3e566a07d785a129d6930c5aca1203ddf6da1ef` at last inspection. The latest branch head is `fad692543cb526e74821b4d11abf2cb667f01032`; its complete CI result is **NOT YET VERIFIED**. No passing result is claimed for the correction until CI tests that exact head.

## Follow-up CI finding — legacy audio assertion

The latest-head CI run `52837375372` exposed one remaining test failure on Python 3.12: `tests/test_mixing.py::test_two_gains_mix_and_loudnorm` expected implicit `loudnorm` even though the silence-safe change intentionally made master normalization opt-in. The application behavior was consistent with the new contract; the older test had not been updated to configure a master chain. The test now explicitly configures `master_chain` before asserting the filter graph, and the `filmtool/mixing.py` module documentation now states the opt-in contract. This is a test-contract alignment, not a weakening of the rendering regression.

Run `52837375372` on Python 3.12 reported **160 passed, 1 failed, 10 skipped** (84% coverage); failure: the stale implicit-normalization assertion. Python 3.10 and 3.11 jobs were still running when inspected. Package and optional Whisper jobs passed. The correction is not yet verified until CI tests the resulting branch head.

## Exact-head acceptance run — 2026-12-30

Workflow run: [52837633342](https://github.com/ljrseals-dev/filmtool/actions/runs/52837633342)  
Tested head: `b28c1a9202272aa4555a90d94544960fec77e0df`  
Branch: `filmtool/hitfilm-acceptance-001`  
Final workflow result: **PASS** (all five jobs completed successfully).

JUnit results retrieved from the run's uploaded artifacts:
- Python 3.10.22: **161 passed, 10 skipped, 0 failures, 0 errors**; duration 11.641 s.
- Python 3.11.18: **161 passed, 10 skipped, 0 failures, 0 errors**; duration 16.852 s.
- Python 3.12.16: **161 passed, 10 skipped, 0 failures, 0 errors**; duration 16.777 s.
- Matrix total: **483 passing test executions; 30 skipped executions; 0 failures**.
- Each matrix run reported 10 skips. Nine are explicit blocked acceptance areas (3D, complete audio workflow, advanced color, desktop automation, full VFX catalogue, preview/export parity, render queue cancellation/progress, advanced editing operations, and tracking/stabilization); the tenth is the display-dependent UI test skipped in the headless full-suite invocation. A separate Xvfb desktop workspace smoke test passed in each matrix job.

Other CI jobs:
- Package wheel build and clean installation: **PASS**.
- Optional Whisper dependency install/import (no model download): **PASS**.
- Python compilation: **PASS** in each matrix job.
- Desktop workspace smoke test under Xvfb: **PASS** in each matrix job.
- CLI smoke test including CPU render and EDL export: **PASS** in each matrix job.

Environment evidence from CI logs:
- Python: 3.10.22, 3.11.18, 3.12.16.
- FFmpeg: `ffmpeg version 8.0.1-3ubuntu2`.
- FFprobe executable was used to probe generated output, but its exact version string was **NOT RECORDED** in this run.
- Renderer fingerprint: FFmpeg / libx264 / CPU filters; GPU encode and GPU filters both reported false. No GPU capability is claimed.
- CLI smoke test reported no render error and no warnings for its generated CPU render.

Artifacts:
- Python 3.10 JUnit/capability artifact ID `18276407137`, digest `sha256:978faafcb86b84e29ed3d630e3f06a36df103beee966b2a7802c0be6a51ec419`.
- Python 3.11 JUnit/capability artifact ID `18277291432`, digest `sha256:a2cd3100de5bec3e6747ff49b3360d0b8c6ea1fe9ded81c316ea8a73d3c5eece`.
- Python 3.12 JUnit/capability artifact ID `18277460145`, digest `sha256:2bd69d466f796fe7c40ce96f8a775da6cbb8db228fb39c3ad57c82bc4b3f2d24`.
- JUnit XML from all three artifacts was downloaded and parsed; each reported 171 tests, 10 skipped, zero failures and zero errors.

Evidence-generation defect found after artifact inspection:
- The workflow invoked `python -m filmtool.cli capabilities`, but `filmtool/cli.py` exposes `main()` as a console entry point and has no module `__main__` guard. Consequently, the three uploaded renderer-capability JSON files were zero bytes despite the workflow step succeeding.
- This defect does not invalidate the JUnit results or the separate CLI smoke test. It does invalidate the capability-inventory artifact for this run.
- Corrected the workflow to invoke the installed `filmtool capabilities` entry point, parse and validate required JSON fields, and record FFmpeg and FFprobe version strings. The new check fails if the inventory or version files are empty or malformed.
- Workflow correction commit: `5f175c475db9b5be1816162bcb21f6cd3eb8c9a9`.
- The corrected workflow has **NOT YET RUN** at the time of this report update. Its validation and version artifacts remain pending a new exact-head CI run.

Audio acceptance boundary:
- The silence-safe default normalization behavior and explicit master-chain filter-graph configuration passed their tests in the 161-test matrix.
- Actual generated-media rendering, AAC output creation, and FFprobe stream inspection passed within the existing render/workflow tests.
- This run does **not** establish decoded AAC sample finiteness (NaN/Inf scan), a dedicated decoded-AAC sample-content assertion, or complete multitrack synchronization/mix acceptance. Those remain **NOT RUN/BLOCKED**, not passed.

Rendered artifact SHA-256 values and full export pixel/audio verification were not persisted as a CI evidence manifest in this run. Do not infer them from successful test names. The generated-media workflow did verify a real CPU render, project reopen, stream presence, and a decoded pixel-color assertion.

## Remaining acceptance work

1. Re-run exact-head CI for workflow evidence correction commit `5f175c475db9b5be1816162bcb21f6cd3eb8c9a9`; confirm non-empty JSON inventory and FFmpeg/FFprobe version files.
2. Add and execute decoded AAC validation that checks stream metadata and scans decoded PCM samples for NaN/Inf; test silence, audio-only, and multitrack fixtures.
3. Persist generated render hashes, export metadata, and pixel/audio verification into CI artifacts.
4. Continue timeline/compositing/effects/color/audio milestones with real implementation and behavior tests. Tracking, stabilization, 3D, advanced color/scopes, full VFX catalogue, advanced edit modes, and render-queue cancellation/progress remain blocked.
5. Keep PR #26 draft until its final acceptance gates are met. Do not merge automatically.
