# NeuralLutPredictor

Filmtool's NeuralLutPredictor milestone adds an offline deterministic baseline for
frame statistics and original cinematic grading profiles, plus validated 3D
LUT generation and strict .cube text import/export.

## Current inference status

The built-in implementation is a **deterministic CPU baseline**, not a trained
neural network. It analyzes normalized RGB samples and creates a repeatable LUT
from one of the built-in original profiles. An optional adapter can be supplied
explicitly by an application; it must return five finite parameters: red, green,
and blue tint offsets (each -0.25..0.25), contrast (0..3), and saturation (0..3).
No model is downloaded, installed, or executed by this module.

## Basic use

```python
from filmtool.neural_lut_predictor import NeuralLutPredictor, generate_lut

pixels = [(0.12, 0.18, 0.24), (0.72, 0.58, 0.41)]
prediction = NeuralLutPredictor().predict(pixels, "neo-noir", strength=0.8)
lut = generate_lut(prediction, size=17)
with open("neo-noir.cube", "w", encoding="utf-8", newline="\n") as output:
    output.write(lut.to_cube())
print(prediction.inference, lut.sha256)
```

## Input and color assumptions

Inputs are normalized, display-referred RGB triples in the range 0..1. Luma
statistics use Rec.709 luma coefficients (0.2126, 0.7152, 0.0722). This is not
a complete color-management system: no camera-log decoding, transfer-function
conversion, chromatic adaptation, ICC profile handling, or display calibration
is performed. Callers must normalize and identify their source color space
before analysis. The generated .cube file uses the identity domain 0..1.

LUT size is limited to 2..33 per axis (at most 35,937 entries). Invalid,
non-finite, out-of-range, malformed, and oversized data is rejected. The
original media is never opened or modified by this module; callers pass samples
and explicitly choose where to write generated LUT text.

## Scope

This module is a prediction and LUT-generation primitive. It does not yet
integrate a video-frame decoder, timeline effect node, preview UI, GPU path,
or bundled neural model. Those require separate integration and verification.
