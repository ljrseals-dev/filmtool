import json

import pytest

from filmtool.sprite_sheet import render_pose_sprite_sheet


def pose_frame(pts, offset=0.0):
    joints = [
        {"name": f"joint_{i}", "xyz": [float(i % 3) + offset, float(i // 3) * 0.1, float(i) * 0.05], "conf": 0.9}
        for i in range(17)
    ]
    return {
        "joints": joints,
        "bones": [[0, 1], [1, 2], [2, 3], [3, 4]],
        "source": {
            "frame_index": pts,
            "pts": pts,
            "time_base": "1/30",
            "coordinate_frame": "camera",
            "units": "metres",
        },
    }


def test_sprite_sheet_renders_timestamped_pose_atlas(tmp_path):
    pytest.importorskip("PIL")
    output = tmp_path / "atlas.png"
    result = render_pose_sprite_sheet(
        [pose_frame(0), pose_frame(1, 0.2), pose_frame(2, 0.4)],
        output,
        columns=2,
        cell_size=(128, 128),
        view="isometric",
    )
    assert output.is_file()
    assert result["frame_count"] == 3
    manifest = json.loads((tmp_path / "atlas.json").read_text())
    assert manifest["sheet_size"] == [256, 256]
    assert [frame["pts"] for frame in manifest["frames"]] == [0, 1, 2]
    assert manifest["image_sha256"] == result["image_sha256"]


def test_sprite_sheet_rejects_non_monotonic_timestamps(tmp_path):
    pytest.importorskip("PIL")
    with pytest.raises(ValueError, match="strictly increasing"):
        render_pose_sprite_sheet([pose_frame(2), pose_frame(1)], tmp_path / "bad.png")


def test_sprite_sheet_refuses_overwrite_and_invalid_dimensions(tmp_path):
    pytest.importorskip("PIL")
    output = tmp_path / "atlas.png"
    render_pose_sprite_sheet([pose_frame(0)], output, cell_size=(64, 64))
    with pytest.raises(FileExistsError):
        render_pose_sprite_sheet([pose_frame(0)], output, cell_size=(64, 64))
    with pytest.raises(ValueError, match="cell_size"):
        render_pose_sprite_sheet([pose_frame(0)], tmp_path / "invalid.png", cell_size=(8, 8))
