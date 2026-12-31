# Neural Bokeh Predictor and Neural-LUT source integration review

## Confirmed repositories

- `ljrseals-dev/neural-brokeh-predictor` — Neural Bokeh Predictor, C++23.
- `ljrseals-dev/Neural-LUT` — neural colour-grade training and 33-point 3D LUT generation.

Both repositories are MIT-licensed in their current main branches. Their current default branch is `main`. No upstream source files are copied or modified by this review.

## Neural Bokeh Predictor

The upstream README describes foreground / subject / background prediction followed by thin-lens circle-of-confusion rendering, circular-disc blur, highlight bloom and optional depth-map input. It is a post-process for still images, not a colorization or grading system.

Inspected source:
- `CMakeLists.txt`: C++23, ZLIB, `nbp_core`, executable and CTest target.
- `src/main.cpp`: `synth`, `train`, and `render` commands; 8-bit image input; optional `--depth`, `--weights`, lens and tracking options.
- `src/render.cpp`: sRGB/linear conversions, circle-of-confusion calculation, depth-sliced disc blur and highlight weighting.
- `LICENSE`: MIT.

Known limitations from the upstream README:
- Bundled segmentation model trained on synthetic shapes; expected poor masks on photographs.
- Depth-map mode is recommended for real images.
- Tracking is an alpha-beta next-frame forecast, not a neural video predictor.
- Hidden background behind a subject cannot be reconstructed; blur halos can remain.
- The documented CLI accepts still-image inputs, not a complete video/timeline stream.

**Filmtool integration:** `filmtool.neural_bokeh_adapter.NeuralBokehAdapter` now wraps the upstream still-image CLI as an ordered PNG frame-sequence operation. It requires explicit weights or a depth-map directory, stages derived frames, checks cancellation between frames, uses a per-sequence tracking-state file, and caches completed sequences in-process. It never overwrites source frames. It is not a native video codec/timeline renderer: Filmtool remains responsible for timestamps and original-audio muxing. Real-footage visual quality, upstream C++ build and full timeline/audio acceptance remain unverified.

## Neural-LUT

The upstream README describes training a neural network from aligned before/after frame pairs and exporting a 33-point `.cube` LUT. It includes a Python implementation under `skill/scripts/` and a C++23 trainer under `cpp/`.

Inspected source:
- `skill/scripts/neural_lut.py`: pair validation, residual neural network training, held-out evaluation, LUT baking and FFmpeg `lut3d` application.
- `skill/scripts/test_neural_lut.py`: synthetic before/after data, held-out error assertion, optional FFmpeg LUT and video checks.
- `cpp/Makefile`: C++23 trainer build and test target.
- `LICENSE`: MIT.

The Python trainer reserves the final sorted pair as held-out data, measures the baked LUT's trilinear lookup error against a no-change baseline, and writes the LUT. Its video command applies the LUT with FFmpeg. The upstream README explicitly cautions that FiveK data is subject to its own terms and that the public dataset download/training have not been run.

**Filmtool integration:** `filmtool.neural_lut_adapter.NeuralLutAdapter` invokes the upstream Python training CLI through an argument-array subprocess call. It requires two or more training pairs plus one held-out pair from a distinct shot, stages that pair last to match the upstream trainer's current split behavior, checks the reported held-out error against the no-change baseline, validates a 33-point LUT with 35,937 finite RGB entries, and records input and output SHA-256 values. It does not auto-apply the LUT. Actual upstream training and representative footage evaluation remain unverified.

## Relationship to Filmtool PR #40

PR #40's current `filmtool.neural_lut_predictor` is explicitly a deterministic fallback/profile baseline, not the trained network from `ljrseals-dev/Neural-LUT`. The current `filmtool.colorization_adapter` is a generic adapter boundary, not an implementation of Neural Bokeh Predictor.

The two upstream projects are separate capabilities:
1. Neural-LUT: learned color grading / LUT training and application.
2. Neural Bokeh Predictor: depth-aware optical bokeh rendering.

Do not conflate either with cinematic colorization. Separate opt-in adapters now exist in `filmtool/neural_lut_adapter.py` and `filmtool/neural_bokeh_adapter.py`, with separate mocked-subprocess unit tests and separate derived outputs. The deterministic `filmtool.neural_lut_predictor` remains a fallback/profile baseline, not the upstream trained network. The generic `filmtool.colorization_adapter` remains unrelated to bokeh.

## Verification status

Source pins recorded in the adapters: Neural-LUT `5ee212cde9d906a4ed9571327e890ee240845e20`; Neural Bokeh `6e7ee4b1ac345b6e71028b8607c05b1aee0e9296`. Adapter tests are written but have not yet been executed in this environment. Upstream Python tests/training, CMake/CTest/build, real-footage visual evaluation, timeline/audio mux validation and desktop before/after UI acceptance remain **NOT RUN**.
