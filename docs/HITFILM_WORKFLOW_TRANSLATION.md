# HitFilm workflow translation for Filmtool

**Work order:** `FILMTOOL-HITFILM-WORKFLOW-LEARNING-AND-IMPLEMENTATION-008`

This document records workflow lessons from historical HitFilm manuals and translates them into Filmtool's independent, OTIO-first architecture. HitFilm is a workflow reference only. No proprietary source, artwork, UI assets, branding, or protected media is used.

## Reference workflow lessons

Historical HitFilm documentation describes two complementary timeline concepts: a track-based Editor sequence for assembling clips and mixing sound, and independent layer-based composite-shot timelines for more involved visual effects. It also describes an end-to-end workflow of media organization, source trimming, timeline assembly, refinement, compositing, audio adjustment, effects/transitions, and export.

References:
- [HitFilm 3 Express User Guide — Editing](https://s3.amazonaws.com/media.hitfilm.com/reference-manual/hitfilm-3-express/HitFilm-3-Express-User-Guide.pdf#page=34)
- [HitFilm Pro 2017 User Guide — Introducing the two timelines](https://s3.amazonaws.com/media.hitfilm.com/reference-manual/hitfilm-pro-2017/HitFilm-Pro-2017-User-Guide.pdf#page=29)
- [FXHOME legacy manual — Timeline panels](https://fxhome-old-reference-manuals.s3.amazonaws.com/hitfilm-standard/timeline_panels.htm)

## Translation principles

1. Keep editorial truth in the OpenTimelineIO project; UI state must not become a second timeline database.
2. Keep Editor-style track editing separate from compositing/layer operations.
3. Use integer project-frame deltas for edit operations and explicit rational-time conversion at media boundaries.
4. Make compound edits transactional and undoable; reject invalid or locked-track operations before mutation.
5. Keep effects non-destructive in project metadata and evaluate them deterministically during render.
6. Treat preview, desktop interaction, and final render as separate acceptance layers; a visible control is not proof of a working export.

## Feature-to-code map

| Workflow concept | Filmtool implementation | Status |
|---|---|---|
| Track-based editor timeline | `filmtool/timeline_session.py`, `filmtool/editor.py`, `ui/filmtool_ui/timeline.py` | PARTIALLY IMPLEMENTED |
| Linked video/audio clips | `filmtool/linked.py`, `tests/test_linked_av.py` | PARTIALLY IMPLEMENTED |
| Desktop linked A/V selection and controls | `ui/filmtool_ui/timeline.py`, `tests/test_timeline_ui_linked.py` | IMPLEMENTED IN THIS BRANCH; CI PENDING |
| Roll, slip, slide, insert, overwrite | `filmtool/nle_core.py`, `filmtool/nle_ops.py` | PARTIALLY IMPLEMENTED |
| Undo/redo and transactional edits | `filmtool/timeline_session.py` | PARTIALLY IMPLEMENTED |
| Track visibility, lock, mute, solo | `filmtool/editor.py`, `filmtool/timeline_session.py`, desktop timeline | PARTIALLY IMPLEMENTED |
| Layer/composite-shot timelines | No independent composite-shot graph/editor verified | NOT IMPLEMENTED |
| Clip transform and basic color/effects | `filmtool/effects.py` and renderer filter compilation | PARTIALLY IMPLEMENTED |
| Chroma key, masks, blend modes, reusable effect stacks | No complete end-to-end implementation verified | NOT VERIFIED |
| Keyframe evaluation | Existing cubic-bezier keyframe evaluator | PARTIALLY IMPLEMENTED |
| Advanced grading, scopes, LUT pipeline | No complete color-managed pipeline verified | NOT IMPLEMENTED |
| Audio filter chains and multitrack mix | Existing audio chain and FFmpeg mixer | PARTIALLY IMPLEMENTED |
| Waveform UI, routing, meters, automation | No complete desktop workflow verified | NOT IMPLEMENTED |
| FFmpeg render and export | Existing renderer, render manager and project export | PARTIALLY IMPLEMENTED |
| Render queue recovery/progress parity | Some resumable rendering exists; full desktop queue acceptance unverified | PARTIALLY IMPLEMENTED |

## Linked A/V desktop workflow added here

- Normal click selects one clip.
- Shift-click adds/removes clips from the current selection.
- Select exactly one video clip and one audio clip, then use **Link selected A/V**.
- The existing transactional `TimelineSession` operation persists the association and records undo history.
- Select either member and use **Unlink A/V** to remove the association without moving or deleting either clip.
- The core link operation remains responsible for track-kind validation, equal source-duration validation, locked-track rejection, and persistence rollback.

## Acceptance boundary

The desktop controls and focused tests in this milestone do not establish multi-clip link groups, linked split propagation, automatic waveform synchronization, composite-shot rendering, advanced color management, or full professional export readiness. Those remain explicit follow-on work. The project must not be described as HitFilm-equivalent or production-ready based on this increment.
