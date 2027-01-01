# FFmpeg hardware backend policy

Filmtool keeps FFmpeg/FFprobe as its media-processing foundation. This module
selects an encoder only after the installed FFmpeg binary lists it and a
one-frame encode succeeds on the current machine.

## Encoder selection

The current preference order is:

1. NVIDIA NVENC (h264_nvenc)
2. Intel Quick Sync (h264_qsv)
3. AMD AMF (h264_amf)
4. Apple VideoToolbox (h264_videotoolbox)
5. Linux VAAPI (h264_vaapi, only when /dev/dri/renderD128 exists)
6. CPU libx264

This is a runtime preference order, not a hardware compatibility guarantee.
The selected encoder is reported in filmtool capabilities. The actual FFmpeg
build, driver, device permissions and supported pixel formats determine
whether a candidate passes its smoke test.

## Separate capabilities

- Hardware encoding and CUDA scaling are probed independently.
- CUDA scaling is enabled only after a real filter-graph smoke test.
- Video decoding remains CPU-backed and is reported as such.
- QSV and VAAPI require hardware-frame upload arguments in their output path.
- A failed hardware render is retried using the software filter graph and
  libx264. The render result records the requested encoder and whether fallback
  occurred.
- CPU-only rendering remains supported with --no-gpu.

## Correctness and limitations

- Hardware availability is not inferred from the operating system or GPU name.
- A compiled encoder that cannot access a usable device is not selected.
- No claim is made that hardware encoding improves quality or speed for every
  project; benchmark the same source, settings and output profile.
- This change does not add GPU decoding, general GPU compositing, DLSS, FSR,
  Frame Generation or a Unity runtime.
- The existing CUDA filter path remains limited by the current FFmpeg graph.
- Export timestamps, audio mapping, OTIO timing and color metadata require
  media-level acceptance tests on each supported backend.

## Diagnostics

Run:

    filmtool capabilities
    ffmpeg -hide_banner -encoders
    ffmpeg -hide_banner -hwaccels
    ffmpeg -buildconf
    ffprobe -version

The capability report is a machine-local observation, not a portable promise.
