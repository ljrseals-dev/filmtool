# Optional NVIDIA cuSOLVER backend

Filmtool provides an opt-in QR least-squares RGB transform fitter. Given paired
source/target RGB samples, it solves a dense calibration problem. This is not a
video filter, neural inference runtime, LUT renderer, or bokeh renderer.

## Backends

- CPU: dependency-free Python fallback; default and always available.
- cuSOLVER: explicitly use the native CUDA bridge or fail closed.
- auto: use cuSOLVER only when a bridge is supplied, a supported device is
  present, and the sample batch contains at least 4,096 rows; otherwise CPU.

Filmtool does not download or install CUDA, drivers, binaries, models, or
dependencies. Importing the adapter does not probe hardware. The native bridge
requires CUDA Toolkit/cuSOLVER/cuBLAS and an NVIDIA GPU with compute capability
7.5 or newer. Build separately with:

    cmake -S native/cusolver -B build/cusolver -DCMAKE_BUILD_TYPE=Release
    cmake --build build/cusolver --config Release

The transform is a row-major 3x3 matrix. No bias term, clipping, gamma/color-
space conversion, or timeline mutation is performed. Supply samples in one
declared working color space and validate held-out residuals before use.

The CUDA implementation uses double-precision QR followed by an upper-
triangular solve. It checks CUDA/cuSOLVER status and resource allocation.
The CPU fallback uses a small normal-equation solve with pivot checks; it is a
portable baseline, not a numerically equivalent substitute for QR on
ill-conditioned data. Rank-deficient inputs fail.

The automatic threshold is conservative policy, not a performance claim.
Benchmark representative sample counts and compare CPU/CUDA coefficients and
held-out residuals before changing it. Device transfer overhead is included.

Only dense cuSOLVER and cuBLAS APIs are used. Deprecated cuSOLVERSP/cuSOLVERRF
and cuSOLVERMG are not used. Evaluate cuDSS for future sparse workloads and
cuSOLVERMp for multi-GPU/multi-node workloads.
