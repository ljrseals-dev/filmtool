# Sprite generation simulation

Filmtool includes a deterministic, offline CPU simulation for exercising the
pose-to-sprite pipeline without a camera, Kinect device, trained pose model,
network access, CUDA, or a diffusion model.

## Run

Install Pillow through the existing optional extra:

    pip install -e '.[sprite]'

Then:

    python -m filmtool.sprite_sim_cli --out ./exports/sprite-sim --frames 24 --fps 12

The simulation writes:

- `pose_frames.json`: synthetic 17-joint camera-space pose sequence.
- `sprite_atlas.png` and `sprite_atlas.json`: rendered atlas and timestamped manifest.
- `depth_preview.png`: procedural depth-style visualization for UI testing.
- `telemetry.json`: measured CPU wall-clock processing rate, elapsed time,
  frame count, and explicit simulation/hardware status.

The run is deterministic in its pose input. Wall-clock telemetry naturally
varies by host. Existing artifacts are protected from accidental overwrite.

## Honest capability labels

The simulator reports `offline_synthetic_simulation`, `pillow_cpu`,
`hardware_acceleration=false`, and `camera_connected=false`. Its depth
preview is procedural and must never be presented as sensor data. Its joint
confidence is a synthetic fixture value, not a model confidence score.

The existing sprite renderer produces a 3D joint-and-bone skeleton atlas,
not a skinned character, surface mesh, photorealistic sprite, or diffusion
output. Real RGB-D capture, calibrated depth, learned pose inference, GPU
acceleration, and production character rendering remain separate integrations.
