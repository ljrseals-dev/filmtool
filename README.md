# filmtool

Agnostic, local-first filmmaking toolkit. OTIO is the canonical timeline; the
renderer is pluggable; every stage reports honest capability status.

## What's implemented

- **OTIO canonical timeline** — clips, gaps, metadata, script-driven timing.
- **Multi-clip rendering** via an FFmpeg `filter_complex` flattener
  (handles gaps, scales/pads clips, falls back to silence for video-only clips).
- **Resumable, content-addressed rendering** — parts keyed on
  `timeline_hash + fps + resolution + frame range + backend fingerprint`.
- **GPU-aware FFmpeg backend** with honest capability reporting (NVENC when
  present, CPU libx264 otherwise; `gpu_filters` reported as `False` because
  `scale_cuda` is not wired up in this release).
- **Cubic-bezier keyframe evaluation** (Newton–Raphson with bisection fallback).
- **Non-destructive audio filter chain** with correct filtergraph escaping.
- **Local ASR captions** via `faster-whisper` (optional dep). SRT/VTT export.
- **Proxy media generation** (`filmtool.proxy.generate_proxy`).
- **Structured StageResult** — every stage returns
  `executed_procedurally | executed_neurally | skipped | failed`.

## Installation

```bash
pip install -e .
pip install -e '.[whisper]'   # optional: local ASR
pip install -e '.[dev]'       # pytest
```

## Usage

```bash
filmtool capabilities                     # probe renderer
filmtool render --project cut.otio --out out.mp4
filmtool render --out demo.mp4            # 4s black/silence demo
filmtool captions in.wav --out cap.srt --format srt
```

## Known limitations

- Only the first video track is rendered by the flattener.
- Transitions are not flattened (clips are hard-cut concatenated).
- `gpu_filters` is reported `False`; `scale_cuda` is not wired.
- `.prproj` interchange is not implemented; use OTIO adapters
  (FCPXML/AAF/EDL) for now.

## License

MIT
