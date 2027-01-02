# OpenPersonGS reconstruction integration

## Scope and implementation status

This feature adds a Python 3 validation/evidence core and explicit backend protocol. It does NOT bundle OpenPersonGS, download model weights, run a turnaround generator, run CUDA/gsplat, calibrate cameras from pixels, refine a Gaussian scene, or render a WebGL viewer. Those capabilities require a separately pinned and authorized backend. CPU support currently covers image validation (when Pillow is installed), PLY parsing, geometry checks, camera projection/reprojection arithmetic, feature-vector validation and evidence hashing. CPU 3D reconstruction is not claimed.

OpenPersonGS source was inspected: its MIT-licensed v0.2.0 repository includes a project state machine, binary little-endian SH0-SH3 PLY validator, camera turnaround auditor, multi-view QA and offline viewer. Filmtool adapts validation and evidence boundaries rather than copying its project workflow. If substantial upstream code is ever copied, retain its copyright and MIT license notice. This initial implementation contains independently authored validation primitives; no OpenPersonGS source files are vendored.

## Filmtool integration

The package is isolated under filmtool.reconstruction. Existing timeline, renderer and project persistence are not replaced. The current main branch does not include the open draft biometric PR #79; this feature therefore exposes a narrow consent-gated 1:1 feature comparison primitive and does not import from that unmerged branch.

## Security and privacy

- Original photographs are read-only inputs; no automatic upload or telemetry.
- Callers supply actor, subject, purpose and consent identifier before invoking a backend or feature comparison.
- Biometric comparison is explicitly 1:1 only. No unknown-person identification, 1:N search, watchlists or automatic identity claims are implemented.
- Model identity and SHA-256 are required for feature vectors; scores are NOT_CALIBRATED and are not probabilities or proof of identity.
- PLY parsing is bounded and rejects unsupported encodings, malformed headers, unexpected payload sizes, missing/duplicate properties and non-finite values.
- Hashes establish byte integrity only. They do not establish source identity, authorship, trusted time or factual truth.
- Backend artifacts must be regular files and must not replace the source image.
- No model weights are downloaded. Backend/model licensing and hash pinning remain the integrator's responsibility.

## Provenance

Evidence schema version 1 binds source digest, dimensions, pipeline version, optional model identity/hash, dependency versions, configuration digest, artifact digests, camera/QA data, warnings/errors and timestamp in canonical JSON. record_sha256 hashes the complete canonical record excluding itself. This is tamper-evident integrity metadata, not a digital signature. Authenticity requires separately managed signing keys and trusted identity/time services.

## Dependencies and runtime

Python >=3.10. Core validators use the standard library. Install the optional reconstruction extra for Pillow-backed image decoding. CUDA, gsplat, NumPy, PyTorch and any generative model are not mandatory dependencies and are not installed or downloaded by this package.

## QA and limitations

QA aggregation fails closed when any caller-supplied check fails. It does not fabricate camera, geometry, visual, multi-view or resource measurements. Camera reprojection evaluates provided camera-space points and observations; it is not a camera calibration solver. Landmark validation validates coordinates only; it does not detect landmarks. Gaussian PLY inspection validates structure and numeric fields; it does not certify visual quality or authenticity.

No performance benchmark, GPU test, full reconstruction, WebGL export or visual QA is claimed until a pinned backend and real test hardware are supplied.
