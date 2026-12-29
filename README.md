# filmtool

Agnostic, local-first filmmaking toolkit. OTIO is the canonical timeline; the
renderer is pluggable; every stage reports honest capability status.

**Version:** 0.3.0 (Alpha)

## What's implemented

- **OTIO canonical timeline** — clips, gaps, metadata, script-driven timing.
- **Multi-track rendering** — all video tracks flattened and composited (overlay);
  audio mixed with `amix`.
- **Basic dissolve transitions** — `SMPTE_Dissolve` → FFmpeg `xfade` (simplified).
- **Resumable, content-addressed rendering** — parts keyed on
  `timeline_hash + fps + resolution + frame range + backend fingerprint`.
- **GPU-aware FFmpeg backend** with honest capability reporting (NVENC when
  present; `gpu_filters` reported `False` until `scale_cuda` is wired).
- **Cubic-bezier keyframe evaluation** (Newton–Raphson + bisection).
- **Non-destructive audio filter chain** with correct filtergraph escaping.
- **Local ASR captions** via `faster-whisper` (optional). SRT/VTT export.
- **Proxy media generation**.
- **Project model** — `Project` with media registry, save/load, proxy batching.
- **Structured StageResult** on every stage.
- **CI** — GitHub Actions runs pytest on Python 3.10–3.12 with FFmpeg.

## Installation

```bash
pip install -e .
pip install -e '.[whisper]'   # optional: local ASR
pip install -e '.[dev]'       # pytest
```

## Usage

```bash
filmtool capabilities
filmtool project-init ./myfilm --name "My Film" --fps 24
filmtool project-status ./myfilm
filmtool render --project ./myfilm --out out.mp4
filmtool render --out demo.mp4            # 4s black/silence demo
filmtool captions in.wav --out cap.srt
```

## Architecture work order

See [docs/FILMTOOL-MASTER-001.md](docs/FILMTOOL-MASTER-001.md) for the full
milestone roadmap (M1–M9), acceptance criteria, and the autonomous-agent master prompt.

## Known limitations

- Advanced transition types beyond dissolve are still hard-cuts.
- Per-frame keyframed effects / color grade not yet injected into the graph (M3).
- `gpu_filters` is `False`; CUDA scale path not wired (M8).
- `.prproj` interchange not implemented; use OTIO adapters (FCPXML/AAF/EDL) (M5).
- No GUI in the core package (M9 is a separate shell).

## License

MIT
