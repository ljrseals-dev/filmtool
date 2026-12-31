import json

import pytest

from filmtool.motion import export_pose_sequence


def pose_frame(pts):
    names = [f"joint_{index}" for index in range(17)]
    joints = [
        {"name": name, "xyz": [float(index), 0.1, 2.0], "conf": 0.9}
        for index, name in enumerate(names)
    ]
    return {
        "joints": joints,
        "bones": [[0, 1], [1, 2], [2, 3]],
        "source": {
            "frame_index": pts // 100,
            "pts": pts,
            "time_base": "1/1000",
            "input_depth_sha256": "a" * 64,
            "coordinate_frame": "camera",
            "units": "metres",
        },
    }


def test_export_pose_sequence_writes_ply_and_manifest(tmp_path):
    project_root = tmp_path / "project"
    project_root.mkdir()
    result = export_pose_sequence(
        [pose_frame(100), pose_frame(200)],
        tmp_path / "assets",
        project_root=project_root,
    )
    assert result["frame_count"] == 2
    first = (tmp_path / "assets" / "frame_000000.ply").read_text()
    assert "element vertex 17" in first
    assert "element edge 3" in first
    manifest = json.loads((tmp_path / "assets" / "sequence.json").read_text())
    assert manifest["frames"][1]["timestamp_seconds"] == pytest.approx(0.2)


def test_export_pose_sequence_rejects_non_monotonic_pts(tmp_path):
    with pytest.raises(ValueError, match="strictly increasing"):
        export_pose_sequence([pose_frame(200), pose_frame(100)], tmp_path / "assets")


def test_export_pose_sequence_omits_invalid_joint_edges(tmp_path):
    frame = pose_frame(100)
    frame["joints"][1]["xyz"] = None
    export_pose_sequence([frame], tmp_path / "assets")
    ply = (tmp_path / "assets" / "frame_000000.ply").read_text()
    assert "element vertex 16" in ply
    assert "element edge 1" in ply
