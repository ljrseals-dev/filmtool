import pytest

from filmtool.pose.hush_adapter import (
    HUSH_PINNED_REVISION,
    HushPoseAdapter,
    PoseIntrinsics,
)


def test_hush_adapter_requires_full_revision_and_model_hash(tmp_path):
    with pytest.raises(ValueError, match="revision"):
        HushPoseAdapter(tmp_path, tmp_path / "engine.plan", expected_engine_sha256="a" * 64,
                        expected_revision="main")
    with pytest.raises(ValueError, match="SHA-256"):
        HushPoseAdapter(tmp_path, tmp_path / "engine.plan", expected_engine_sha256="bad")
    adapter = HushPoseAdapter(tmp_path, tmp_path / "engine.plan",
                              expected_engine_sha256="a" * 64)
    assert adapter.expected_revision == HUSH_PINNED_REVISION


def test_intrinsics_reject_invalid_focal_lengths():
    with pytest.raises(ValueError, match="focal"):
        PoseIntrinsics(0, 366, 256, 212, 512, 424).validate()


def test_intrinsics_require_integer_dimensions():
    with pytest.raises(ValueError, match="integers"):
        PoseIntrinsics(366, 366, 256, 212, 512.5, 424).validate()
