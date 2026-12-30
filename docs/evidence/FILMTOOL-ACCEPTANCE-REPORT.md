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
