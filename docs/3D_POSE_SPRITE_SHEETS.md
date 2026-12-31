# 3D pose sprite sheets

Filmtool can rasterize timestamped 17-joint camera-space pose sequences into a
PNG atlas. The renderer projects the 3D points through a fixed front, side,
top, or isometric view. One sequence-wide camera fit prevents frame-to-frame
scale jitter. The accompanying JSON manifest records PTS, rational time base,
source frame index, cell geometry, and the PNG SHA-256.

Install the optional renderer dependency:

    pip install -e '.[sprite]'

Example:

    from filmtool.motion import export_pose_sequence
    from filmtool.sprite_sheet import render_pose_sprite_sheet

    # pose_frames is a sequence returned by the pinned pose adapter.
    render_pose_sprite_sheet(
        pose_frames,
        "exports/session-atlas.png",
        columns=4,
        cell_size=(256, 256),
        view="isometric",
    )

The output is a transparent PNG atlas and a same-stem JSON manifest. Existing
outputs are not overwritten unless `allow_overwrite=True` is explicit.

## Representation and limits

This is a deterministic 3D stick-skeleton raster renderer. It is useful for
motion review, animation blocking, contact sheets, and downstream sprite
workflows. It does not reconstruct a surface mesh, generate textures, rig or
skin a character, interpolate missing poses, or claim photorealistic output.
For production character sprites, feed verified mesh/rig assets into a
separately pinned Blender or other 3D rendering backend.
