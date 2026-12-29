# filmtool

**Agnostic, local-first filmmaking toolkit**

`filmtool` is a Python package that turns the recurring production-blocking complaints of open-source NLEs into a clean, verifiable architecture:

| Complaint | How filmtool solves it |
|-----------|------------------------|
| CPU-only rendering bottlenecks | `FFmpegRenderer` probes for NVENC / CUDA and switches to GPU encode; reports `gpu_encode=False` honestly on CPU machines |
| Renders cannot resume after crash | `RenderManager` keys every chunk on timeline hash + fps + resolution + frame range + backend. Existing parts are reused |
| Keyframe handles snap / overshoot; no bezier data | `KeyframeTrack` stores explicit in/out handles and evaluates with Newton–Raphson cubic-bezier |
| Audio limited to gain/pan | `AudioChain` models an ordered list of FFmpeg filter nodes; compiles to `-af` at render time and round-trips through OTIO metadata |
| Auto-captions fail with compile-flag errors | `Captioner` is an interface; `WhisperCaptioner` is a pluggable adapter that reports `skipped_with_reason` when the binding is absent |
| `.prproj` missing; XML import strips metadata | Canonical model is **OpenTimelineIO**; adapters exist for FCPXML, AAF, EDL |

Built on the modular, stage-verifiable philosophy of [aetherion-studio](https://github.com/ljrseals-dev/aetherion-studio).

---

## Architecture mandates

1. **Timeline is the single source of truth** – every editorial decision lives in an OTIO `Timeline`.
2. **Script/timing provenance** – measured voice durations become frame-accurate clip times; re-recording a line shifts everything downstream.
3. **Renderer-agnostic execution** – abstract `Renderer` interface; concrete `FFmpegRenderer` with hardware fallback.
4. **Resumable, hash-verified rendering** – content-addressed parts; never silently discard completed work.
5. **Keyframes as evaluated data** – cubic-bezier curves; the renderer asks “value at *t*?”.
6. **Audio as a non-destructive filter chain** – serialised into OTIO metadata, compiled only at render time.
7. **Local ASR captions** – Whisper (via faster-whisper) timed against the timeline.
8. **Honest capability reporting** – every stage returns `executed_procedurally | executed_neurally | skipped_with_reason | failed_with_error`.

---

## Install

```bash
# core
pip install -e .

# with local Whisper (optional)
pip install -e ".[whisper]"

# dev / tests
pip install -e ".[dev]"
```

**System requirement:** FFmpeg must be on `PATH` (any recent build; NVENC-enabled builds enable GPU paths automatically).

---

## Quick start

```bash
# Probe what this machine can actually do
filmtool capabilities

# Demo bezier evaluation
filmtool demo-keyframes

# Demo audio-chain compilation
filmtool demo-audio

# Render a short script-driven timeline (colour-bars + tone, resumable)
filmtool render --out demo.mp4 --fps 30 --width 1280 --height 720

# Transcribe an audio file (requires filmtool[whisper])
filmtool captions --audio voice.wav --out caps.srt --model base
```

### Python API

```python
from filmtool import (
    ScriptLine,
    build_timeline_from_script,
    FFmpegRenderer,
    RenderManager,
    Keyframe,
    KeyframeTrack,
    AudioChain,
    FilterNode,
)

# 1. Script → timeline
lines = [
    ScriptLine("l1", "Alice", "Hello", measured_duration=2.0),
    ScriptLine("l2", "Bob", "World", measured_duration=2.5),
]
tl = build_timeline_from_script(lines, fps=30.0)

# 2. Keyframes
opacity = KeyframeTrack([
    Keyframe(0.0, 0.0, out_handle=(0.42, 0.0)),
    Keyframe(1.0, 1.0, in_handle=(0.58, 1.0)),
])
print(opacity.value_at(0.5))

# 3. Audio chain
chain = AudioChain.loudnorm().add(FilterNode("equalizer", {"f": "1000", "g": "2"}))
af = chain.compile_ffmpeg_af()

# 4. Resumable render
renderer = FFmpegRenderer(prefer_gpu=True)
mgr = RenderManager(renderer, cache_dir=".filmtool/cache")
mgr.render_resumable(tl, "out.mp4", fps=30, width=1920, height=1080)
```

---

## Package layout

```
filmtool/
├── pyproject.toml
├── LICENSE                 # MIT
├── README.md
├── filmtool/
│   ├── __init__.py
│   ├── timeline.py         # OTIO wrapper + script-driven timing
│   ├── keyframes.py        # cubic-bezier evaluation
│   ├── audio.py            # filter-chain model → FFmpeg -af
│   ├── renderer.py         # abstract Renderer + FFmpegRenderer (GPU)
│   ├── render_manager.py   # resumable part logic
│   ├── captions.py         # Captioner ABC + WhisperCaptioner
│   └── cli.py
└── tests/
    ├── test_keyframes.py
    ├── test_audio.py
    ├── test_timeline.py
    ├── test_render_manager.py
    └── test_captions.py
```

---

## Limitations (honest reporting)

- The reference `FFmpegRenderer.render_part` currently generates procedural colour bars / sine tone when no source media is supplied. Full OTIO → complex filter-graph flattening is an intentional extension point.
- GPU paths require an NVENC-capable FFmpeg build and a compatible NVIDIA GPU. On other machines the backend falls back to libx264 and sets `gpu_encode=False`.
- `WhisperCaptioner` needs the optional `faster-whisper` extra. If it is absent the stage raises `NotImplementedError` so callers can surface `skipped_with_reason`.
- No GUI is included; the core is deliberately headless so any UI (Qt, web, terminal) can sit on top of the same OTIO data model.
- Project interchange with Premiere `.prproj` is possible via OTIO adapters / external converters; a first-class `.prproj` writer is not yet implemented.

---

## Roadmap

1. **Foundation** – OTIO data model + GPU-aware FFmpeg renderer + proxy media *(this release)*
2. **Core editing UX** – draggable trim handles, per-track selection, graph editor for bezier keyframes
3. **Audio & captions** – richer filter presets, caption track editable on the timeline
4. **Interchange** – OTIO import/export bridges for common NLE formats, migrate-project wizard
5. **AI / generative** – layer decomposition and model-management hooks inspired by aetherion-studio
6. **Stability** – memory-leak tests, low-memory mode, multi-hour timeline stress tests

---

## License

MIT – see [LICENSE](LICENSE).

Third-party models and FFmpeg builds retain their own licenses; filmtool never redistributes model weights.
