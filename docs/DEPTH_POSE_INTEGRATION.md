# Hush Kinect depth-pose adapter

Filmtool provides an optional, isolated adapter for the Hush Kinect Pose
implementation in ljrseals-dev/fuzzy-happiness.

## Scope

The upstream estimator accepts a depth frame in metres, applies range gating,
morphological cleanup and center-square preprocessing, runs a TensorRT engine,
then back-projects 17 joint heatmaps into camera-space coordinates. It is a
single-person depth estimator. It is not an RGB-only pose estimator, a
multi-person tracker, a full-body mesh reconstruction system, or a surveillance
identity system.

The adapter accepts one already-decoded 2D depth array. It does not open a
Kinect device or decode proprietary depth-video streams. Those are separate
capture/decoder integrations.

## Pinned source and model identity

Default source revision:

    83e5b476e3893879c515919caea972d6e50c0322

The adapter verifies the checked-out Git revision and requires the caller to
supply the approved SHA-256 digest of the TensorRT engine. It never downloads
source, weights or engines. A revision or model-hash mismatch fails closed.

## Optional dependencies

Install Filmtool with its pose extras:

    pip install '.[pose]'

The Hush inference environment additionally requires compatible TensorRT,
PyCUDA and CUDA runtime/driver components. The upstream integration notes list
TensorRT 8.6+, CUDA, OpenCV and CMake for the C++ path. Python inference also
requires the matching TensorRT/PyCUDA runtime. These dependencies are not
installed automatically by Filmtool and must be validated on the target host.

## Python usage

    from filmtool.pose.hush_adapter import HushPoseAdapter, PoseIntrinsics

    adapter = HushPoseAdapter(
        "/opt/src/fuzzy-happiness",
        "/opt/models/student_fp16.plan",
        expected_engine_sha256="<approved 64-character SHA-256>",
    )
    intrinsics = PoseIntrinsics(
        fx=366.0, fy=366.0, cx=256.0, cy=212.0,
        width=512, height=424,
    )
    skeleton = adapter.estimate(
        depth_frame_metres,
        intrinsics,
        project_root="/path/to/project",
        artifact_id="camera-01:depth-frame-125",
        frame_index=125,
        pts=375375,
        time_base="1/30000",
    )

The worker runs in a child Python process. The input must be a finite,
non-negative 2D array in metres with dimensions matching the camera intrinsics.
The adapter validates the 17-joint response and can append a provenance event
to the Filmtool project.

## Verification limits

- Unit tests validate pin, model-hash and camera-input contracts.
- TensorRT execution has not been run in generic CI.
- Kinect v2/Azure Kinect hardware capture is not implemented by this adapter.
- GPU inference and latency are NOT RUN until verified on the target hardware.
- Hush's upstream C++ build is explicitly unverified by its own integration
  guide; Filmtool does not rely on that C++ path here.
- Pose coordinates are camera-space metres, not a rigged character or a
  production-ready animation clip. Rig retargeting, multi-frame motion
  smoothing, BVH/glTF export and sprite rendering remain future increments.
