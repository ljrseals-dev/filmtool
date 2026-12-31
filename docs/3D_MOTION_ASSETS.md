# 3D motion assets

Filmtool can export validated Hush 17-joint pose frames as a sequence of
camera-space PLY skeleton assets plus a JSON manifest.

Each PLY contains valid joint points with confidence and joint index, plus
edges for bones whose two endpoints are valid. The manifest preserves original
frame index, presentation timestamp, rational time base, source model
identity, and PLY SHA-256.

    from filmtool.motion import export_pose_sequence

    assets = export_pose_sequence(
        skeleton_frames,
        "exports/mocap-session",
        project_root="my-filmtool-project",
        artifact_id="camera-01:session-0001",
    )

The PLY sequence can be inspected in Blender, MeshLab, or another PLY-capable
3D tool and used as input to downstream rigging/animation work.

## Important distinction

These are 3D joint-and-bone reference assets, not a reconstructed human mesh,
skinned rig, BVH animation, glTF animation, or rendered sprite sheet. Hush
currently provides one person's 17-joint depth-based pose. Missing joints are
omitted from each PLY frame rather than fabricated. The exporter requires
strictly increasing source presentation timestamps and refuses to silently
reorder frames.

When a Filmtool project root is supplied, every PLY and the sequence manifest
are added to the project's append-only provenance ledger.
