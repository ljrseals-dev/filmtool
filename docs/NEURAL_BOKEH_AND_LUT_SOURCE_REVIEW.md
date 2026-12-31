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

**Filmtool integration boundary:** treat bokeh as an independent optical post-process, not as colorization and not as a LUT. Preserve original frames and write processed outputs separately. A production timeline integration needs a frame-sequence adapter, stable frame dimensions/rates, audio passthrough, caching, cancellation and deterministic restore. Until that is implemented and tested, do not claim native timeline-wide bokeh support.

## Neural-LUT

The upstream README describes training a neural network from aligned before/after frame pairs and exporting a 33-point `.cube` LUT. It includes a Python implementation under `skill/scripts/` and a C++23 trainer under `cpp/`.

Inspected source:
- `skill/scripts/neural_lut.py`: pair validation, residual neural network training, held-out evaluation, LUT baking and FFmpeg `lut3d` application.
- `skill/scripts/test_neural_lut.py`: synthetic before/after data, held-out error assertion, optional FFmpeg LUT and video checks.
- `cpp/Makefile`: C++23 trainer build and test target.
- `LICENSE`: MIT.

The Python trainer reserves the final sorted pair as held-out data, measures the baked LUT's trilinear lookup error against a no-change baseline, and writes the LUT. Its video command applies the LUT with FFmpeg. The upstream README explicitly cautions that FiveK data is subject to its own terms and that the public dataset download/training have not been run.

**Filmtool integration boundary:** this is the actual neural color-grade training source. Use aligned, shot-separated before/after frames; retain the held-out-vs-no-change acceptance gate; record LUT size, source hashes, model/training settings and LUT SHA-256; and apply the resulting LUT as a non-destructive timeline effect. Never silently train on the same shot used for validation or auto-apply a LUT that fails the held-out gate.

## Relationship to Filmtool PR #40

PR #40's current `filmtool.neural_lut_predictor` is explicitly a deterministic fallback/profile baseline, not the trained network from `ljrseals-dev/Neural-LUT`. The current `filmtool.colorization_adapter` is a generic adapter boundary, not an implementation of Neural Bokeh Predictor.

The two upstream projects are separate capabilities:
1. Neural-LUT: learned color grading / LUT training and application.
2. Neural Bokeh Predictor: depth-aware optical bokeh rendering.

Do not conflate either with cinematic colorization. A separate, opt-in adapter is needed for each, with independent tests, stage results, outputs and rollback. The current PR should not be accepted as completing either upstream integration until those adapters and their real-source acceptance tests exist.

## Verification status

Repository and source inspection completed through GitHub. No upstream build, CTest, Python test, training run, model download or visual sample render was executed during this review. Those remain **NOT RUN**.
