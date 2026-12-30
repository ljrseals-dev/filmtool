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
