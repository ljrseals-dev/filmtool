# Offline audio loudness analysis

Filmtool includes an explicit, read-only EBU R128 analysis pass in
`filmtool.audio_analysis`.

```python
from filmtool.audio_analysis import measure_loudness

report = measure_loudness("mixdown.wav")
print(report.integrated_lufs)       # LUFS
print(report.loudness_range_lu)     # LU
print(report.true_peak_dbfs)        # dBFS, true-peak estimate from FFmpeg
```

The function invokes FFmpeg without a shell, reads the media only, and returns
measurements from the final `ebur128=peak=true` summary. Missing binaries,
invalid media, timeout, failed FFmpeg execution, or incomplete diagnostics
raise explicit errors; no values are guessed.

This feature does not normalize audio, limit peaks, write metadata, provide
sample-accurate live meters, or guarantee compliance with a delivery spec.
True-peak results depend on the FFmpeg build and filter implementation.
