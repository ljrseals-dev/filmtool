# OpenPersonGS reconstruction integration

## Implemented capability

Filmtool provides a Python 3, offline-first validation and evidence foundation plus a caller-supplied reconstruction backend protocol. It does not yet bundle or execute OpenPersonGS or generative model weights. The current implemented components are image validation, SHA-256, binary little-endian Gaussian PLY structural validation (SH0-SH3), geometry bounds, camera reprojection arithmetic, landmark-coordinate validation, multi-view indexed 3D correspondence consistency, camera-frustum attribution, canonical provenance and fail-closed QA.

The frustum attribution module reports whether a Gaussian center projects inside a calibrated camera frame. It does not perform rasterization, depth testing, alpha compositing or occlusion reasoning; do not describe this result as rendered visibility. Multi-view correspondence consistency assumes caller-supplied corresponding 3D points and does not estimate camera poses or solve correspondence.

## Explicit non-goals

This package does not implement facial recognition, biometric feature extraction or matching, person re-identification, identity inference, automated threat/intent judgments or autonomous consequential actions. Landmark coordinates are generic geometric annotations only. All consequential interpretation remains human-reviewed.

## OpenPersonGS and references

OpenPersonGS source and its MIT license were inspected. No upstream source files are vendored. Its project orchestration, camera auditing, Gaussian PLY validation and offline viewer informed the adapter boundaries. Rust3D was reviewed for rendering and geometry concepts; no Rust source is copied and it is not a runtime dependency. Prompt-Playbook-Pro patterns informed evidence-first validation.

## Backend boundary

A caller-supplied backend must be separately pinned, licensed and explicitly authorized. The adapter requires actor/subject/purpose/consent context, validates source and output boundaries, requires backend identity/version, checks optional model digest format and confines artifacts to the requested output directory. This contract is not an OpenPersonGS adapter implementation. No model weights are downloaded.

## Provenance and trust

Evidence schema version 1 records source digest, dimensions, pipeline version, optional model identity/hash, dependency versions, configuration digest, artifact digests, camera/QA data, warnings/errors and timestamp. Canonical JSON and SHA-256 detect changes to the record. Hash integrity is not authenticity, authorship, trusted time or factual truth; signatures and trust roots require separate key management.

## Dependencies and validation

Python >=3.10. Core validators use the standard library. Pillow is an optional dependency for image decoding. CUDA, gsplat, PyTorch and generative models are not mandatory dependencies. Synthetic test fixtures only. No CPU 3D reconstruction, full OpenPersonGS run, GPU test, visual benchmark, automatic camera calibration, landmark detector or offline WebGL viewer is claimed until implemented and verified.
