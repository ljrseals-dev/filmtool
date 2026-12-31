# Filmtool M1 Professional Timeline Acceptance Report

Work order: `FILMTOOL-M1-TIMELINE-PRO-ENGINEERING-004`
Repository: `ljrseals-dev/filmtool`
Report status: **IN PROGRESS — NOT ACCEPTED**
Last reconciled: 2026-12-30

## Ground truth and stacked PR state

The original feature work was developed as a stacked dependency chain. GitHub currently reports all four implementation PRs as merged:

| PR | Scope | Merged result | State |
|---|---|---|---|
| [#26](https://github.com/ljrseals-dev/filmtool/pull/26) | Deterministic acceptance foundation | `6834852b687b0fd45deede8a879b11b266eb6727` | Merged |
| [#27](https://github.com/ljrseals-dev/filmtool/pull/27) | M1 timeline session and ripple operations | `c8bf839244a631a0be2535396d9594caeef34801` | Merged into stacked feature branch |
| [#28](https://github.com/ljrseals-dev/filmtool/pull/28) | Desktop timeline session integration | `ca92b5040deb5158cf641f8b6cf01ac2acc1b429` | Merged into stacked feature branch |
| [#29](https://github.com/ljrseals-dev/filmtool/pull/29) | Frame-exact roll, slip, slide, ripple trim, insert and overwrite operations | `b087aec0ebcf01a0d28d7bf64107160ed82c0041` | Merged into stacked feature branch |

PR #26 is merged to `main`. PRs #27–#29 were merged sequentially into `filmtool/m1-timeline-editing-001`. Their merge status does **not** mean their changes were already present on `main`.

The integration PR [#30](https://github.com/ljrseals-dev/filmtool/pull/30) promotes the complete stacked feature branch to `main`.

At integration PR creation:
- Base: `main`, SHA `6834852b687b0fd45deede8a879b11b266eb6727`
- Head: `filmtool/m1-timeline-editing-001`, SHA `b087aec0ebcf01a0d28d7bf64107160ed82c0041`
- Compare: 28 commits ahead and 11 commits behind the merge base; GitHub subsequently reported the PR mergeable.
- The integration PR must pass its own CI against current `main` before merge.

## PR #29 exact-head verification

PR #29 head: `3a5f081cef8d06929075b76f1fc26b922029cda2`

- Push workflow [52854508311](https://github.com/ljrseals-dev/filmtool/actions/runs/52854508311): **PASS**, all five jobs.
- Pull-request workflow [52854533001](https://github.com/ljrseals-dev/filmtool/actions/runs/52854533001): **PASS**, all five jobs.
- Both workflows completed Python 3.10, 3.11 and 3.12 test jobs, package build/clean installation, optional Whisper dependency installation/import, renderer capability inventory, Xvfb desktop workspace smoke test, and CLI smoke test.
- Core edit math tests were separately reported as 10 passed, including 5,000 deterministic randomized edit attempts.
- Adapter tests are present in `tests/test_nle_ops.py`; that module uses `pytest.importorskip("opentimelineio")`, so confirm from the workflow logs whether those tests ran or were skipped. Do not infer their execution solely from a green overall suite.
- Syntax compilation passed in the authoring environment.
- Existing full test suite and real-media render tied specifically to these six operations were not reported as separate local evidence.

## Implemented capability inventory

| Capability | Current evidence | Status |
|---|---|---|
| Timeline session and bounded undo/redo | PR #27 tests | PASS for tested engine scenarios |
| Ripple delete | Engine and desktop tests | PASS for tested scenarios |
| Track visibility and renderer exclusion | Engine/render-graph tests | PASS for tested scenarios |
| Desktop split, source trim, drag release, track lock and reload | PR #28 Xvfb tests | PASS for tested scenarios |
| Mute/solo undo, redo and persistence | PR #28 Xvfb tests | PASS for tested scenarios |
| Roll | `nle_core.py`, deterministic unit tests | PASS for tested math; adapter/GUI acceptance not established |
| Slip | `nle_core.py`, deterministic unit tests | PASS for tested math; adapter/GUI acceptance not established |
| Slide | `nle_core.py`, deterministic unit tests | PASS for tested math; adapter/GUI acceptance not established |
| Ripple trim | Existing session operation and new core operation | PARTIAL; UI acceptance not established |
| Insert | `nle_core.py`, deterministic unit tests | PASS for tested math; adapter/GUI acceptance not established |
| Overwrite | `nle_core.py`, deterministic unit tests | PASS for tested math; adapter/GUI acceptance not established |
| Multi-selection | No accepted implementation evidence | BLOCKED |
| Visible snap guides / complete frame ruler | No accepted implementation evidence | BLOCKED |
| Clip thumbnails / audio waveforms | No accepted implementation evidence | BLOCKED |
| Rate adjustment | No accepted implementation evidence | BLOCKED |
| Linked audio/video movement | New adapter operates one track at a time | BLOCKED |
| J-cuts / L-cuts | No accepted implementation evidence | BLOCKED |
| Transition-aware roll/slip/slide/insert/overwrite | Adapter rejects transitions and nested items | BLOCKED |
| Audio gain, fades, keyframes and automation | Not accepted in this milestone | NOT RUN |
| Compositing and advanced effects integration | Not accepted in this milestone | NOT RUN |
| Real edited-media render using the six new operations | No specific output artifact recorded | NOT RUN |
| Large timeline performance and recovery | No measurements recorded | NOT RUN |

## PR #29 implementation boundaries

- `nle_core.py` implements frame-exact single-track edit math with immutable input items.
- `nle_ops.py` adapts operations to an OpenTimelineIO project track and attempts project-save rollback.
- The adapter edits one track at a time. Linked audio/video is **not** moved or synchronized automatically.
- Tracks containing transitions or nested items are rejected.
- The core tests exercise math and randomized invariants; this does not establish GUI wiring or rendered-output correctness.
- The adapter test module conditionally skips when OpenTimelineIO is unavailable. Confirm actual test collection/execution in CI logs.
- The adapter's clip identity and rollback behavior still require deeper integration coverage, including a failure after track mutation and a full project reopen.

## Required next acceptance work

1. Verify PR #30 CI against current `main`, including whether adapter tests executed rather than skipped.
2. Review the adapter for clip-ID behavior, save rollback, track mutation safety, source-handle validation and project persistence.
3. Add GUI controls and user interaction for roll, slip, slide, insert and overwrite; do not advertise operations that are only callable through Python.
4. Define and implement linked A/V behavior before claiming synchronized editing.
5. Implement transition-aware behavior or continue refusing unsupported transition cases visibly and safely.
6. Render a deterministic local-media project using each supported edit operation; inspect decoded frames, audio, timing, metadata and SHA-256.
7. Add performance tests for large timelines and recovery tests for interrupted saves.
8. Keep all remaining limitations visible in the capability matrix.

## Definition of done

**NOT COMPLETE.** The stacked code contains a timeline session, desktop integration and six new single-track editing math operations. The application has not yet demonstrated a complete professional editing workflow, linked A/V editing, advanced audio, compositing, or rendered acceptance for the new operations. No production-readiness or HitFilm-parity claim is made.


## Work order 003 continuation — 2026-12-30

Feature branch: `filmtool/m1-nle-complete-integration-003`  
Base SHA: `a9ebb45668a2d0de4ddffdf835fd8761dd194e06`

### Changes written to the feature branch

- Added six allow-listed `TimelineSession.apply()` operations: `roll_edit`, `slip_edit`, `slide_edit`, `nle_ripple_trim`, `insert_edit`, and `overwrite_edit`. These delegate to the existing frame-exact core and OTIO adapter rather than duplicating edit math.
- Added session integration tests for operation dispatch, undo/redo, track-lock rejection, insert/overwrite behavior, and transition rejection.
- Added desktop timeline buttons and frame-delta controls for the six operations. Insert/overwrite use the selected clip as the source and the playhead as the destination on the selected track.

### Current acceptance status

| Area | Status | Evidence |
|---|---|---|
| Session operation registration | WRITTEN — NOT RUN | `filmtool/timeline_session.py` |
| Six operation UI controls | WRITTEN — NOT RUN | `ui/filmtool_ui/timeline.py` |
| New integration tests | WRITTEN — NOT RUN | `tests/test_timeline_session_nle.py` |
| Linked A/V transaction | BLOCKED | Existing adapter remains single-track; no linked relationship contract has been established |
| Transition/nested-item behavior | PARTIAL | Adapter explicitly rejects transitions and nested items; test added but not executed |
| Persistent project edits | EXISTING | Project save path used by adapter; new operations have not been tested across reopen |
| Undo/redo | EXISTING + NEW TESTS | Session-local history; new tests not executed |
| FFmpeg rendered acceptance | NOT RUN | No six-operation rendered-media evidence |
| FFprobe verification | NOT RUN | No six-operation output evidence |
| Python 3.10/3.11/3.12 | NOT RUN HERE | Local runtime inventory previously found only Python 3.13.5 |
| Desktop Xvfb acceptance | NOT RUN | No GUI run evidence for new controls |

### Explicit limitations

Linked audio/video editing is not implemented by this continuation. The six operations currently target one selected track and do not coordinate linked tracks. The UI insert/overwrite workflow duplicates the selected clip as the source; it does not provide a separate source-monitor workflow. Transition and nested-item tracks remain safely rejected by the adapter. Undo/redo remains session-local and is not persisted across application restarts.

### Verification and delivery record

- No local tests have been executed for this continuation.
- GitHub workflow runs for the new commits were not returned by the workflow-run lookup at the time of this report; CI status is therefore **UNVERIFIED**, not PASS.
- No real-media render was performed.
- This report is an evidence ledger, not a claim that the definition of done has been met.
- PR and head SHA are to be recorded after PR creation and CI inspection.

**Work order 003 status: INCOMPLETE — DO NOT MERGE.**
