# FILMTOOL-MASTER-001 — Autonomous Engineering Work Order

**Project:** filmtool (ljrseals-dev/filmtool)  
**Version baseline:** 0.2.0 (Alpha)  
**Work order ID:** FILMTOOL-MASTER-001  
**Goal:** Evolve the current local-first, OTIO-canonical toolkit into a complete, professional, local-first filmmaking environment.

This document is the **master prompt**. Feed it (or sections of it) to an autonomous coding agent, or use it as the human engineering backlog. Every milestone ends with testable acceptance criteria and an explicit honesty gate (do not claim capabilities that are not implemented).

---

## North-star principles (never violate)

1. **OTIO is the single source of truth.** No renderer owns editorial state.
2. **Renderer-agnostic.** Abstract `Renderer`; concrete backends report real capabilities.
3. **Resumable & content-addressed.** Every render part is keyed on timeline hash + params + backend fingerprint.
4. **Honest stage results.** Every pipeline stage returns `StageResult` (`executed_procedurally | executed_neurally | skipped | failed`).
5. **Local-first.** No cloud dependency for core editing, rendering, captions, or proxies.
6. **MIT core.** Third-party models/codecs keep their own licenses; document them.

---

## Current baseline (v0.2.0) — what already works

| Area | Status |
|------|--------|
| OTIO timeline + script-driven timing | Done |
| Timeline hash + duration fallback | Done |
| Cubic-bezier keyframes | Done |
| Audio filter chain with escaping | Done |
| Multi-clip flattener (1 video track, hard cuts, gaps) | Done |
| FFmpegRenderer (NVENC probe, honest `gpu_filters=False`) | Done |
| Resumable RenderManager with fingerprint keys | Done |
| Whisper captions + boundary-safe SRT/VTT | Done |
| Proxy generation | Done |
| StageResult contract | Done |
| Unit tests (19) | Done |

**Known gaps called out in README:** first video track only, no transitions, no CUDA filters, no `.prproj`.

---

## Milestone roadmap

### M1 — Multi-track & transitions (core timeline fidelity)
**Priority:** P0  
**Outcome:** Flattener renders all video tracks (composited) and supports basic cross-dissolve transitions.

Acceptance:
- [ ] Flattener walks every `TrackKind.Video` track; lower tracks composite under higher.
- [ ] `otio.schema.Transition` of type `SMPTE_Dissolve` produces an FFmpeg `xfade` (or equivalent) segment.
- [ ] Gaps still produce black + silence.
- [ ] Unit tests: 2-track timeline, 1 transition between two clips.
- [ ] README limitations updated (remove “only first track”; keep “advanced transitions TBD”).

### M2 — Project model & media registry
**Priority:** P0  
**Outcome:** A `Project` object that owns an OTIO timeline, a media root, proxy map, and metadata.

Acceptance:
- [ ] `filmtool.project.Project` with `load/save` (directory or single `.filmtool.json` + `.otio`).
- [ ] Media registry maps logical IDs → absolute paths; relative paths resolve against project dir.
- [ ] `generate_proxies()` batch-runs `proxy.generate_proxy` for all external references.
- [ ] CLI: `filmtool project init|open|status`.

### M3 — Effects, color, and property keyframes on the timeline
**Priority:** P1  
**Outcome:** Per-clip opacity, transform (x/y/scale/rotate), and a basic color-grade node, driven by `KeyframeTrack`.

Acceptance:
- [ ] Metadata schema under `clip.metadata["filmtool"]["effects"]`.
- [ ] Flattener injects `colorchannelmixer` / `eq` / `overlay` + `rotate`/`scale` from evaluated keyframes at segment midpoints (full per-frame animation later).
- [ ] Tests for metadata round-trip and filter injection.

### M4 — Multitrack audio + mastering chain
**Priority:** P1  
**Outcome:** Audio tracks mix; per-track and master `AudioChain`; loudnorm at master.

Acceptance:
- [ ] Flattener mixes all `TrackKind.Audio` (or audio from video clips) with `amix`.
- [ ] Master chain compiled last.
- [ ] Test: two clips with different gain → mixed output graph contains `amix` and `loudnorm`.

### M5 — Interoperability bridges
**Priority:** P1  
**Outcome:** Import/export FCPXML and EDL via OTIO adapters; documented AAF path.

Acceptance:
- [ ] `filmtool interchange import-fcpxml|export-fcpxml|export-edl`.
- [ ] Round-trip test on a small timeline (clips + markers preserved where OTIO supports them).

### M6 — CI, packaging, release hygiene
**Priority:** P0 (can run in parallel)
**Outcome:** GitHub Actions runs tests on every PR; tagged releases build wheels.

Acceptance:
- [ ] `.github/workflows/ci.yml` — pytest on 3.10/3.11/3.12, FFmpeg installed.
- [ ] `pyproject.toml` version bump policy documented.
- [ ] Branch protection recommended (docs only if no admin rights).

### M7 — AI-assisted offline features
**Priority:** P2  
**Outcome:** Scene detection, optional object tracking hooks, caption alignment to timeline cuts.

Acceptance:
- [ ] `filmtool.analysis.scene_detect(path) -> list[float]` (PySceneDetect or FFmpeg `select`).
- [ ] Captions re-timed against timeline after cuts (offset map).
- [ ] All AI stages return `StageResult.neural` or `.skipped`.

### M8 — GPU filter path & backend abstraction expansion
**Priority:** P2  
**Outcome:** Optional `scale_cuda` path when available; Vulkan/VideoToolbox probes documented as future backends.

Acceptance:
- [ ] When `prefer_gpu` and CUDA filters exist, use hwupload/scale_cuda/hwdownload; set `gpu_filters=True` only then.
- [ ] Capability fingerprint includes filter path.

### M9 — UI shell (optional, separate package)
**Priority:** P3  
**Outcome:** Headless core remains pure; a thin Qt or web UI consumes OTIO + StageResult.

Acceptance:
- [ ] No UI code in `filmtool` core package.
- [ ] Example `examples/minimal_ui.md` describing the data contracts.

---

## Master prompt for an autonomous agent

```
You are a senior filmmaking-software engineer. Your task is to execute
FILMTOOL-MASTER-001 against the existing filmtool repository (baseline v0.2.0).

Rules:
1. Never claim a capability that is not implemented and tested.
2. Keep OTIO as the only editorial source of truth.
3. Every new stage returns filmtool.stage.StageResult.
4. Prefer small, reviewable commits; one milestone per PR when possible.
5. Update README limitations after every milestone.
6. Run pytest and fix failures before declaring a milestone done.
7. Do not add cloud services or non-local model downloads without an explicit
   opt-in extra and a skipped StageResult when unavailable.

Current priority order: M1 → M2 → M6 → M3 → M4 → M5 → M7 → M8 → M9.

For each milestone:
- Implement the code under filmtool/
- Add or extend tests under tests/
- Update README.md
- Leave a short CHANGELOG entry
```

---

## Non-goals (explicit)

- Real-time playback engine (proxy + external player is enough for now).
- Commercial codec SDKs that cannot be redistributed under MIT.
- Cloud rendering, accounts, or telemetry.
- Full DaVinci/Premiere feature parity in one release cycle.

---

## Definition of done for MASTER-001

MASTER-001 is complete when M1, M2, and M6 are merged, CI is green, and the
README accurately describes multi-track + transitions + project model, with
all new tests passing on a clean clone.
