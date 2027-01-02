# filmtool

Agnostic, local-first filmmaking toolkit. OTIO is the canonical timeline; the
renderer is pluggable; every stage reports honest capability status.

**Version:** 0.11.0 (Alpha)

## What's implemented

- **Prompt Playbook Pro and reusable presets** — 28 playbooks, intent-aware rendering cue planning, independently inspectable visual prompt sections, and four validated presets: coastal vérité bloom, architectural daylight, studio product accuracy, and natural landscape morning. Presets are packaged and loadable offline; see [prompt integration](docs/PROMPT_PLAYBOOK_INTEGRATION.md) and [cue planner](docs/RENDERING_CUE_PLANNER.md).

- **Visual Simulation workspace** — six synthetic scenarios, ten camera presets, renderer-neutral material/assembly metadata, deterministic animation tracks, and a desktop 2D schematic with play/pause/reset, speed selection and event timeline. It is not a live hardware twin or 3D/PBR viewport; see [visual simulation](docs/VISUAL_SIMULATION_SCENE_MODEL.md).
- **Autonomous timed-system fault replay** — deterministic compound-fault priority, elapsed-time sensor/door/reminder guards, 28-compartment simulated inventory transitions, explicit recovery gates and execution report fingerprint. Simulation only; no HIL or physical actuation. See [advanced timed-system replay](docs/AUTONOMOUS_TIMED_SYSTEMS_ADVANCED.md).\n- **OTIO canonical timeline** — clips, gaps, metadata, script-driven timing.
- **Multi-track rendering** — all video tracks flattened and composited (overlay);
  audio mixed with `amix`.
- **Basic dissolve transitions** — `SMPTE_Dissolve` → `xfade` + `acrossfade`.
- **Resumable, content-addressed rendering** — parts keyed on
  `timeline_hash + fps + resolution + frame range + backend fingerprint`.
- **GPU-aware FFmpeg backend** — NVENC, QSV, AMF, VideoToolbox and Linux VAAPI
  encoders are selected only after a one-frame test succeeds; CUDA scaling is
  probed independently. Hardware render failures retry with the CPU/libx264 path.
  See [hardware backend policy](docs/FFMPEG_HARDWARE_BACKENDS.md).
- **Cubic-bezier keyframe evaluation** (Newton–Raphson + bisection), with
  deterministic per-frame FFmpeg evaluation for animated effects.
- **Non-destructive audio filter chain** with correct filtergraph escaping.
- **Integrated audio mixer (in progress)** — OTIO-persisted channel strips, offline FFmpeg gain/balance processing, main outputs, pre/post sends, submix routing, cycle checks, safe ordered inserts, and a desktop console with vertical faders, EQ/compressor shortcuts, routing and send controls. Automation is persisted but not yet connected to transport or export.
- **Local ASR captions** via `faster-whisper` (optional). SRT/VTT export.
- **Proxy media generation**.
- **Project model** — `Project` with media registry, save/load, proxy batching.
- **Analog-video effects** — opt-in, non-destructive, versioned clip metadata and portable presets for composite chroma bleed/noise, VHS wear/tracking/dropout/generation-loss approximations, and CRT-inspired scanlines, vignette and curvature through the existing FFmpeg graph. These are stylized effects, not physical NTSC/VHS reconstruction.
- **Clip effects** — opacity, x/y, scale, rotate and brightness/contrast/
  saturation via `set_effects(clip, ...)`; animated values are evaluated
  per frame.
- **Mixing and mastering** — dedicated audio tracks, clip/track/master chains
  via `set_chain`; loudnorm (-16 LUFS target) on the mix unless the master
  chain is set otherwise.
- **Linked A/V editing** — explicit persisted video/audio associations, synchronized transactional move/trim, and desktop Shift-click selection with link/unlink controls (see [workflow map](docs/HITFILM_WORKFLOW_TRANSLATION.md)).
- **Interchange** — FCPXML import/export and EDL export:
  `filmtool interchange export-edl in.otio out.edl`
  (`pip install -e '.[interchange]'`). AAF: install `otio-aaf-adapter` and
  convert with OTIO's `otioconvert`; filmtool does not wrap or test it.
- **Analysis** — `filmtool scenes video.mp4`; caption re-timing with
  `filmtool captions in.wav --timeline edit.otio --out cap.srt`; a plug-in
  hook for object tracking.
- **Structured StageResult** on every stage.
- **Hollywood template discovery** — bounded variable-driven search plans, a versioned local catalog with validation and provenance/rights evidence, deterministic multi-filter search, favorites and collections, and an integrated desktop discovery gallery; discovery only, with no asset downloads or timeline changes.
- **CI** — GitHub Actions runs pytest on Python 3.10–3.12 with FFmpeg.

## Optional language and LLM assistance

Language preferences and OpenAI-compatible LLM assistance are opt-in and disabled by default. Local Ollama/LM Studio endpoints and explicitly authorized remote HTTPS endpoints are supported. No media is attached automatically.

The desktop assistant includes 28 filmmaking playbooks, evaluation records, prompt version history, hygiene checks, five-question diagnostics, defensive patch audits, structured edit-plan validation, preview, explicit apply and undo. The catalogue includes a dedicated 3D rendering-vocabulary playbook for selectable materials, lighting, geometry and camera/post cues. See [docs/PROMPT_PLAYBOOK_INTEGRATION.md](docs/PROMPT_PLAYBOOK_INTEGRATION.md) and [docs/LLM_AND_LANGUAGE.md](docs/LLM_AND_LANGUAGE.md).


## Hollywood template discovery

The discovery-only API supports noir, Hollywood feature-film, music-video, genre, visual-treatment, editing-style, music, and HD/4K/6K/8K search dimensions. The desktop toolbar opens a local gallery with search, genre/rights filters, and template detail inspection. The versioned JSON catalog supports validation, deterministic search, favorites, collections, and provenance-backed rights approval. It does not crawl automatically, download assets, apply templates, or claim that resolution tags prove rendering support. See [docs/HOLLYWOOD_TEMPLATE_DISCOVERY.md](docs/HOLLYWOOD_TEMPLATE_DISCOVERY.md) and [docs/CINEMATIC_GRADING_COLORIZATION.md](docs/CINEMATIC_GRADING_COLORIZATION.md).

Example:

    from filmtool import TemplateCatalog, build_search_plan
    plan = build_search_plan({
        "genre": ["film noir", "science fiction"],
        "production": ["Hollywood feature film", "music video"],
        "resolution": ["UHD 4K", "8K"],
    }, max_queries=12)
    catalog = TemplateCatalog()
    catalog.save("templates/catalog.json")

## Installation

```bash
pip install -e .
pip install -e '.[whisper]'   # optional: local ASR
pip install -e '.[dev]'       # pytest
```

## Usage

```bash
filmtool capabilities
filmtool project init ./myfilm --name "My Film" --fps 24
filmtool project status ./myfilm
filmtool project add ./myfilm clip.mp4
filmtool render --project ./myfilm --out out.mp4
filmtool render --out demo.mp4            # 4s black/silence demo
filmtool render --project ./myfilm --out out.mp4 --overwrite  # explicitly replace an existing export
filmtool captions in.wav --out cap.srt
```

Existing render outputs are never silently overwritten. The CLI requires
`--overwrite` for an existing destination; the desktop application asks for
confirmation before authorizing replacement. The render manager writes to a
temporary file and only publishes the completed output.

## Releases

Versions follow `MAJOR.MINOR.PATCH`: bump MINOR per milestone and PATCH for
fixes, in both `pyproject.toml` and `filmtool/__init__.py`. Recommended branch
protection on `main`: require a pull request and passing CI.
Pushing a `v*` tag builds a wheel and attaches it to a GitHub release.

## Desktop shell (optional)

A separate Tkinter package, no server:

```bash
pip install -e ./ui
filmtool-ui
```

Data contracts are in [examples/minimal_ui.md](examples/minimal_ui.md).
Captions are offline unless you pass `--allow-download`.

## Architecture work order

See [docs/FILMTOOL-MASTER-001.md](docs/FILMTOOL-MASTER-001.md) for the full
milestone roadmap (M1–M9), acceptance criteria, and the autonomous-agent master prompt.

## Known limitations

- Scene detection is an FFmpeg pixel heuristic, reported as procedural.
- No object tracker is included; tracking reports skipped without one.
- A caption split by a cut repeats its full text in each part.
- Advanced transitions TBD: only dissolves between two items; others are hard cuts.
- Loudnorm is single-pass, so measured loudness may miss the target.
- Audio chains accept only listed filters with plain values.
- Chunked renders rebuild the full graph per chunk (slow on long timelines),
  and AAC joins between chunks may be audible.
- Cache keys do not detect a source file replaced under the same name.
- Cubic-bezier keyframe curves are approximated by deterministic piecewise-linear
  expressions sampled at 16 subdivisions per key interval. Crop, animated LUTs,
  and animated effect-stack ordering are not implemented.
- CUDA covers scaling of the bottom video track only; decoding, compositing
  and effects run on the CPU, so speed may not improve.
- Future backends, not implemented or probed: Vulkan (`scale_vulkan`) and
  Apple VideoToolbox (`h264_videotoolbox`).
- `.prproj` interchange not implemented; use OTIO adapters (FCPXML/AAF/EDL).
- FCPXML drops transitions; EDL allows one video track; effects and audio
  chains are not exported.
- Timeline edit-plan application currently supports clip reorder and source-range trim only; other edit suggestions remain advisory.
- The desktop assistant requires an explicitly configured model provider for generation; template browsing, prompt preview and validation work offline.

## License

MIT


The Visual Simulation workspace includes a deterministic software 3D preview
for synthetic assemblies, with selectable camera presets and timeline-driven
motion. It is an illustrative flat-shaded preview, not a physically based
renderer or hardware monitor.
