# Filmtool Neural-LUT and Neural Bokeh adapters

## Reviewed source pins

- Neural-LUT: `ljrseals-dev/Neural-LUT` at `5ee212cde9d906a4ed9571327e890ee240845e20`.
- Neural Bokeh Predictor: `ljrseals-dev/neural-brokeh-predictor` at `6e7ee4b1ac345b6e71028b8607c05b1aee0e9296`.

The adapters do not clone repositories, install dependencies, fetch weights, or execute setup scripts. The host must provide a checkout at the exact reviewed pin and an already-built/installed executable. Recheck source and pin before updating either constant.

## Neural-LUT

`NeuralLutAdapter` invokes the upstream Python CLI using argument arrays (no shell). It requires two or more training pairs plus one explicit held-out pair. The held-out shot ID must be distinct from all training shot IDs. Since upstream currently holds out only the final lexically sorted pair, the adapter stages that pair last. It validates the reported held-out error against the no-change baseline, validates a 33-point LUT with 35,937 finite RGB entries, and records source/input/output SHA-256 values.

This is actual upstream training invocation, not the deterministic Filmtool baseline predictor. Python dependencies (NumPy and Pillow) must already be installed in the chosen environment. Training is opt-in and can be expensive. No dataset is bundled. A validated output can be attached non-destructively with `set_timeline_lut(timeline, result.lut_path, intensity=0.0..1.0, source_commit=result.source_commit)`. The timeline stores and rechecks the LUT SHA-256 before render, rejecting modified or missing LUT content. The flattener applies the 3D LUT and blends it against the original composite at the selected intensity; `clear_timeline_lut` restores the ungraded timeline without changing source media.

## Neural Bokeh Predictor

`NeuralBokehAdapter` wraps the upstream still-image CLI as an ordered PNG frame-sequence operation. It requires exactly one explicit depth-map directory or weights file. Depth maps use the upstream `FRAME_STEM.pgm` naming convention. It uses a per-sequence tracking-state file, stages all frames before committing outputs, checks cancellation between frames, and caches completed sequences in-process by source/depth/settings hash.

This is not a native video codec or timeline renderer. Filmtool must retain frame timestamps and mux the original audio separately. The upstream renderer is still-image only. Its segmentation model was trained on synthetic shapes; depth-map mode is recommended for real footage. Tracking is an alpha-beta forecast, not neural video tracking.

## Reversibility

Both adapters write to separate output paths. They never overwrite source frames. Remove the derived LUT/effect reference or discard the derived bokeh output to restore the original media. The bokeh adapter's temporary outputs are discarded if a frame fails or cancellation is observed before commit.

## Verification status

Adapter unit tests are added with mocked subprocess boundaries. They do not prove upstream training, C++ build, visual quality, or footage compatibility. Run the upstream Python test and CMake/CTest suite against the exact pinned source, then run representative real-footage tests before production acceptance.
