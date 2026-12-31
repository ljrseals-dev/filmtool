# Cinematic grading and colorization integration

Filmtool now has two independent opt-in subsystems.

## Timeline-wide grading
`filmtool.color_grading` stores a validated grade in OTIO timeline metadata.
The renderer compiles it after track compositing, so it applies consistently to
the complete timeline without rewriting source media. `clear_timeline_grade`
removes the grade metadata and restores the ungraded render. Intensity 0 is the
before state; 1 is the configured look. Controls include shadow, midtone and
highlight RGB balance, contrast, saturation, and original noir/Hollywood looks.

Skin-tone protection uses FFmpeg color-balance luma preservation and restrained
chroma adjustments. It is **not semantic skin detection or a face-aware mask**.
Scene-aware suggestions are deterministic heuristics over caller-supplied RGB
samples, not a trained scene-understanding model.

## Neural LUT prediction
`filmtool.neural_lut_predictor` provides deterministic analysis and validated
3D .cube generation. Its built-in inference is a CPU baseline, **not a trained
neural network**. External predictors must be explicitly injected. LUTs are
not automatically applied to media.

## Colorization adapter
`filmtool.colorization_adapter` is a separate opt-in adapter boundary.
Disabled or unconfigured adapters skip without changing input frames. A
configured adapter must return exactly one non-empty output per input frame.
A `CallableColorizerAdapter` can wrap an already initialized in-memory colorizer. Filmtool does not load DeOldify, clone repositories, fetch model weights, or change PyTorch checkpoint-loading policy. The upstream cinematic-colorization bootstrap currently performs a runtime clone/download and overrides `torch.load(weights_only=False)`; that bootstrap is intentionally not imported or executed. Its optional DeOldify runtime must be separately pinned, reviewed, installed and initialized by the host application.
Adapter errors fail the stage and preserve the caller's original frame sequence.

## Reversibility and tests
Timeline grading is reversible by removing the timeline metadata. Colorization
returns a separate output sequence and never overwrites its input sequence.
Both paths have isolated tests; the LUT predictor has its own test module.
Actual neural inference, semantic skin masks, temporal optical-flow consistency,
and desktop before/after preview controls remain unimplemented until separately
provided and verified.
