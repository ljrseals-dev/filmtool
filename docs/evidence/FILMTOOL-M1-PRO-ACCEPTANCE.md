# Filmtool M1 Professional Timeline Acceptance Report

Work order: `FILMTOOL-M1-TIMELINE-PRO-ENGINEERING-004`  
Repository: `ljrseals-dev/filmtool`  
Report status: **IN PROGRESS — NOT ACCEPTED**  
Last reconciled: 2026-12-30

## Ground truth and dependency chain

The current `main` ref was compared with the recorded PR #26 base and is identical:

- `main`: `7b12948d597bf1a62d76464a1c9e082026b5fe14`
- PR #26: `filmtool/hitfilm-acceptance-001` → `main`
- PR #27: `filmtool/m1-timeline-editing-001` → PR #26 branch
- PR #28: `filmtool/m1-timeline-ui-session-001` → PR #27 branch

All three PRs remain open and draft. None was merged, closed, or retargeted.

| PR | Head SHA | Base SHA | Commits | Changed files | State |
|---|---|---|---:|---:|---|
| #26 | `3b940acf87de000f25f3c444bddb3867195c523d` | `7b12948d597bf1a62d76464a1c9e082026b5fe14` | 46 | 33 | Open / draft |
| #27 | `79f7a309205ff8b205b98964c840f155fed71332` | `3b940acf87de000f25f3c444bddb3867195c523d` | 4 | 3 | Open / draft |
| #28 | `82b5aadf926a3dea11f87af057498af6a699a193`* | `79f7a309205ff8b205b98964c840f155fed71332` | 16* | 5* | Open / draft |

`*` PR #28 values are the latest inspected state before this report update. The report commit itself will advance the branch head; re-fetch metadata for the final SHA. PR #28 remained open, draft, and mergeable.

All PRs reported mergeable at reconciliation. No review submissions were present at that time.

## CI evidence

### PR #26

- PR workflow: [52839107949](https://github.com/ljrseals-dev/filmtool/actions/runs/52839107949) — PASS, five jobs.
- Push workflow: [52839931840](https://github.com/ljrseals-dev/filmtool/actions/runs/52839931840) — PASS, five jobs.
- Reported Python matrix: 163 passed, 10 skipped per version (3.10, 3.11, 3.12).
- Package build/clean install, optional Whisper import, Xvfb workspace smoke, CLI smoke and renderer capability validation reported passing.
- This is foundation evidence, not proof of M1 editor acceptance.

### PR #27

- Exact-head workflow: [52840328027](https://github.com/ljrseals-dev/filmtool/actions/runs/52840328027) — PASS.
- The PR adds video-track visibility filtering in the render flattener, a session-backed OTIO editing facade, ripple trim/delete, snapping helper, bounded in-memory undo/redo and unit tests.
- The engine tests cover persistence, undo/redo, locked-track rejection, visibility filtering and snap helper behavior.
- Advanced editing and UI integration are not established by this engine CI alone.

### PR #28

- Original inspected head: `e02291161a8f31d91c8e7f440cc77dfc66347ee9`.
- Initial PR workflow: [52842527190](https://github.com/ljrseals-dev/filmtool/actions/runs/52842527190). Python 3.10 and 3.11 jobs passed; package and Whisper jobs passed; Python 3.12 was still running at the last poll. No all-green conclusion is recorded.
- The Xvfb job on Python 3.11 executed `tests/test_workspaces_ui.py` and `tests/test_timeline_panel_session.py`: 2 passed.
- CLI smoke rendered generated media and exported EDL. This is a smoke test, not a full M1 render acceptance test.
- Follow-up code commits:
  - `014d9e8f7a75be1e7583d163fa41e8bcd9f44ea3` — add track audio state to the session operation allow-list.
  - `c4560ed16da09880e2e81d68e17015891da6bb91` — route UI mute/solo through session-backed undo history.
  - `25446cdbb1873ce491d38b6478e5391dc0b297dd` — add Xvfb test for mute/solo undo, redo and persistence.
- New-head push workflow: [52843768577](https://github.com/ljrseals-dev/filmtool/actions/runs/52843768577).
- New-head PR workflow: [52843773854](https://github.com/ljrseals-dev/filmtool/actions/runs/52843773854).
- Follow-up push workflow [52844161152](https://github.com/ljrseals-dev/filmtool/actions/runs/52844161152) on `c089a9efe14e1424245f5bcc006fc8449565f9a1`: package and Whisper jobs PASS; all three Python jobs FAIL in the Xvfb stage because the new test expected an explicit `solo: false` metadata key after undo, while the correct restored state omits the key (default false). The workspace test and ripple/visibility UI test passed under Xvfb; the mute/solo test passed through mute, undo/redo and failed at that overly strict solo assertion.
- The same result was observed on PR workflow [52844170166](https://github.com/ljrseals-dev/filmtool/actions/runs/52844170166).
- Root cause of the earlier Xvfb failure on head `25446cdbb1873ce491d38b6478e5391dc0b297dd`: `TimelinePanel._apply()` did not accept/forward keyword arguments, so calls with `muted=` or `solo=` failed. Corrected in `6b82c2bf7afc0f0e6910cb22399afef6267f8334`; the following run verified the existing workspace UI test passed.
- Test-contract correction: `63aae31d1eb3c4dd7f3f8833424dda74e03f5f23` now treats absent `solo` metadata as the documented default false value after undo.
- Follow-up test commit `63aae31d1eb3c4dd7f3f8833424dda74e03f5f23` corrected the first default-false assertion. Its CI exposed the same default-false assumption in the persisted-project assertion; this was a test expectation issue, not a product-state mutation.
- Final test correction: `69393dee2debc05fadf8fb1ec7bf6e6927fd1597` now uses `settings.get("solo", False)` after reopening. This matches the data contract: an unset solo flag is false.
- Exact-head push workflow [52844498101](https://github.com/ljrseals-dev/filmtool/actions/runs/52844498101) — **PASS**, all five jobs.
- Exact-head PR workflow [52844505759](https://github.com/ljrseals-dev/filmtool/actions/runs/52844505759) — **PASS**, all five jobs.
- Both workflows tested `69393dee2debc05fadf8fb1ec7bf6e6927fd1597`. Python 3.10.22, 3.11.18 and 3.12.16 each reported **179 passed, 12 skipped, zero failures** in the full suite.
- Dedicated Xvfb desktop stage on all three Python versions: **3 passed** — production workspace workflow, timeline undo/redo/ripple-delete/visibility, and track mute/solo undo/redo/persistence.
- Package wheel build and clean install: PASS. Optional Whisper dependency installation/import: PASS. Renderer capability validation: PASS. CLI CPU render/probe and EDL export smoke: PASS.
- Artifacts from PR workflow 52844505759 (code-tested head `69393dee2debc05fadf8fb1ec7bf6e6927fd1597`):
  - Python 3.10 artifact `18279702549`, SHA-256 `63bc0ddf39d66f9000590ed468c4563aac9141c7aa34c161c7584c2a62e77e43`.
  - Python 3.11 artifact `18277599842`, SHA-256 `7c3db80f369f0857fcd7bb53f5c405e9e361d4df63b1fd2f3349150c1055061a`.
  - Python 3.12 artifact `18279411451`, SHA-256 `060850569545f396e15688fd3ab32990d8f15560ad1683725cc865d7f12ab13c`.
- Additional desktop test commit `e33e193fe685a01385f84642c25e90361f0d3ad3` covers split, source trim, drag positioning through the panel release handler, lock rejection without mutation, unlock via undo, and project reload preserving clip identity/position.
- The first run on that test exposed a test-only assumption that an undone lock persists as explicit `locked: false`. The model correctly removes the metadata key; the test was corrected in `82b5aadf926a3dea11f87af057498af6a699a193` to interpret absent lock metadata as unlocked.
- Exact-head push workflow [52845154084](https://github.com/ljrseals-dev/filmtool/actions/runs/52845154084) — **PASS**, all five jobs.
- Exact-head PR workflow [52845161292](https://github.com/ljrseals-dev/filmtool/actions/runs/52845161292) — **PASS**, all five jobs.
- Both workflows tested code head `82b5aadf926a3dea11f87af057498af6a699a193`. Python 3.10.22, 3.11.18 and 3.12.16 each reported **179 passed, 13 skipped, zero failures** in the full suite.
- Dedicated Xvfb desktop stage on all three Python versions: **4 passed** — production workspace workflow; timeline undo/redo/ripple-delete/visibility; mute/solo undo/redo/persistence; and split/trim/drag/lock/reopen acceptance.
- Package wheel build/clean install, optional Whisper install/import, renderer capability validation and CLI CPU render/probe plus EDL export smoke all passed.
- The report-only commit after the code-tested head will change PR #28's branch SHA without changing tested code. PR #28 remains draft and no merge is authorized.
- This closes the tested PR #28 integration scenarios above. It does **not** complete the broader M1 professional editing acceptance listed below.

## Capability inventory

Status terms: PASS = executed and verified for the stated scope; FAIL = executed and failed; BLOCKED = not implemented or safely unsupported; NOT RUN = not executed; PARTIAL = implementation or evidence covers only part of the requested behavior.

| Capability | Implementation / evidence | Status |
|---|---|---|
| OTIO project timeline as editing source of truth | PR #27 session operations and PR #28 panel integration | PARTIAL |
| Clip identity | Persistent clip IDs in editor inventory | PASS for engine tests |
| Clip selection | Single-clip canvas selection | PARTIAL |
| Multi-selection | No implementation identified | BLOCKED |
| Playhead navigation | Canvas click moves playhead; frame/timecode display | PARTIAL |
| Timeline zoom and horizontal scrolling | Zoom scale and scrollbars in panel | PARTIAL |
| Frame snapping | Engine helper tested; no visible snap guide or drag integration established | PARTIAL |
| Drag-and-drop | Xvfb test drives panel release handler and verifies frame placement; physical pointer automation/drag preview not verified | PARTIAL |
| Split at playhead | Xvfb UI test verifies 24/72-frame split and undo | PASS for tested scenario |
| Source trim | Xvfb UI test verifies source-range trim and undo | PASS for tested scenario |
| Ripple delete | Engine and UI; Xvfb undo/redo test | PASS for tested scenario |
| Ripple trim | Engine operation; UI test currently exercises source trim, not ripple trim | PARTIAL |
| Undo/redo | Session snapshot stack; tested for ripple delete/visibility | PARTIAL |
| Undo/redo for mute/solo | Xvfb tests verify mute/solo undo, redo and persistence across all supported Python versions | PASS for tested scenario |
| Track locking | Xvfb test verifies locked edit rejection without mutation and undo unlock | PASS for tested scenario |
| Video track visibility | Session operation and render flattener filtering | PASS for engine test; UI test partial |
| Mute/solo rendering semantics | Existing track audio metadata and renderer behavior | NOT FULLY ACCEPTED |
| Save/reopen project | Xvfb test detaches/reloads project and verifies clip identity/position; full application process restart NOT RUN | PARTIAL |
| Roll edit | Not implemented | BLOCKED |
| Slip edit | Not implemented | BLOCKED |
| Slide edit | Not implemented | BLOCKED |
| Insert / overwrite edit | Not implemented as professional editing operations | BLOCKED |
| Rate adjustment | Not implemented | BLOCKED |
| Linked audio/video movement | Not implemented | BLOCKED |
| J-cuts / L-cuts | Not implemented | BLOCKED |
| Visible snap guides and frame ruler | Not implemented | BLOCKED |
| Clip thumbnails / waveforms | Not implemented in the inspected panel | BLOCKED |
| Track height adjustment / context menus | Not implemented | BLOCKED |
| Audio gain, fades, keyframes and automation | Not accepted | BLOCKED |
| Real rendered M1 edit acceptance | No output artifact tied to an M1 editing scenario | NOT RUN |
| Large timeline/performance/recovery tests | No evidence in this milestone's inspected changes | NOT RUN |

## Known implementation boundaries

- Undo history is in-memory and session-local. Project edits persist; undo history does not survive application restart.
- The timeline panel currently exposes one selected clip at a time.
- The current canvas drag interaction has no visible drag preview or snap guide.
- Ripple operations reject tracks containing transitions rather than attempting unsafe transition rewrites.
- Ripple trim is limited to shortening within the current source range. Extending requires verified source handles and is not inferred.
- The desktop tests currently cover a narrow Xvfb scenario, not the full requested desktop workflow.
- The UI panel does not yet demonstrate a complete project open/create/save/close/reopen acceptance path.
- Existing CI render evidence from PR #26 validates the general renderer foundation, not each M1 timeline edit.

## Required next acceptance work

1. Wait for and inspect both exact-head PR #28 workflows `52843768577` and `52843773854`, including all jobs and failed/cancelled steps.
2. Add/verify Xvfb coverage for selection, split, drag positioning, trim, track lock rejection, keyboard shortcuts, and project save/close/reopen.
3. Ensure all supported track state edits route through `TimelineSession`, including mute/solo.
4. Implement multi-selection, frame ruler, visible snap guides and frame-accurate playhead/drag behavior.
5. Implement advanced operations only with source-handle, synchronization, transition, lock and rollback tests.
6. Add renderer-level output tests for edited video and synchronized audio, including output metadata, decoded-frame/sample checks and SHA-256.
7. Run Python 3.10, 3.11 and 3.12, package build/install, CLI and Xvfb desktop acceptance on the final PR head.
8. Reconcile all PR heads/bases and dependency CI again. Keep PRs draft until acceptance passes.

## Definition-of-done assessment

**NOT COMPLETE.** The timeline session engine and desktop integration are real, but this milestone does not yet meet the requested professional editing, full desktop workflow, advanced-operation, renderer, audio/video synchronization, or complete acceptance requirements. No production-readiness or HitFilm-parity claim is made.
