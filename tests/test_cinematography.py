import math
import pytest

from filmtool.cinematography import (
    CameraCatalog, CameraPath, CameraPose, build_rig, camera_fov, depth_of_field,
    field_of_view, get_look_preset, hyperfocal_distance, nd_exposure_factor,
    plan_shot, set_project_camera_setup,
)


def test_catalog_loads_offline_and_preserves_provenance():
    catalog = CameraCatalog()
    assert len(catalog.cameras()) == 20
    alexa = catalog.get("arri_alexa35")
    assert alexa["spec_status"] == "manufacturer_profile"
    assert alexa["source_ids"] == ["arri_alexa35"]


def test_catalog_rejects_duplicate_camera_ids():
    data = {"schema_version": 1, "cameras": [{"id": "x"}, {"id": "x"}]}
    with pytest.raises(ValueError):
        CameraCatalog(data=data)


def test_catalog_period_and_filter():
    catalog = CameraCatalog()
    assert any(c["id"] == "mitchell_bnc" for c in catalog.period(1940)["cameras"])
    assert all(c["medium"] == "Digital" for c in catalog.cameras(medium="Digital"))


def test_fov_and_anamorphic_squeeze():
    normal = field_of_view(50, 36, 24)
    wide = field_of_view(50, 36, 24, squeeze=2)
    assert normal["horizontal_degrees"] == pytest.approx(39.6, abs=0.2)
    assert wide["horizontal_degrees"] > normal["horizontal_degrees"]


def test_camera_fov_unknown_sensor_fails_closed():
    with pytest.raises(ValueError, match="unknown"):
        camera_fov("phantom_high_speed", 50)


def test_depth_of_field_and_hyperfocal():
    h = hyperfocal_distance(50, 2.8, 0.03)
    dof = depth_of_field(50, 2.8, 2000, 0.03)
    assert h > 29000
    assert 0 < dof["near_mm"] < 2000 < dof["far_mm"]


def test_nd_exposure_factor_and_invalid_values():
    assert nd_exposure_factor(3) == 8
    with pytest.raises(ValueError):
        nd_exposure_factor(-1)
    with pytest.raises(ValueError):
        nd_exposure_factor(True)


def test_build_rig_is_catalog_only():
    rig = build_rig("arri_alexa35", "LPL", lens_profile="spherical_prime",
                    accessories=["matte_box"], filters=["nd_09"])
    assert rig["physical_fit"].startswith("NOT_VERIFIED")
    with pytest.raises(ValueError):
        build_rig("arri_alexa35", "EF")


def test_camera_path_interpolates_position_and_orientation():
    a = CameraPose((0, 0, 0), (1, 0, 0, 0))
    b = CameraPose((10, 0, 0), (0, 0, 0, 1))
    path = CameraPath(((0.0, a), (10.0, b)))
    mid = path.sample(5)
    assert mid.position == pytest.approx((5, 0, 0))
    assert sum(x*x for x in mid.orientation) == pytest.approx(1)
    assert path.sample(-1) == a


def test_camera_path_rejects_duplicate_times():
    pose = CameraPose((0, 0, 0))
    with pytest.raises(ValueError):
        CameraPath(((0, pose), (0, pose)))


def test_shot_planner_marks_non_rendering_capability():
    shot = plan_shot("documentary", subject="street vendor", movement="handheld",
                     composition={"rule_of_thirds": True, "negative_space": "right"})
    assert shot["capability"].startswith("SHOT_PLAN_ONLY")


def test_coastal_verite_preset_is_composable():
    preset = get_look_preset("coastal_verite_bloom", {"bloom": "subtle"})
    assert preset["parameters"]["framing"] == "off_center_rule_of_thirds"
    assert preset["parameters"]["bloom"] == "subtle"
    with pytest.raises(ValueError):
        get_look_preset("coastal_verite_bloom", {"unlisted": True})


def test_project_camera_setup_uses_existing_metadata():
    class Project:
        metadata = {}
    project = Project()
    set_project_camera_setup(project, {"camera_id": "arri_alexa35", "focal_length_mm": 35})
    assert project.metadata["camera_setup"]["camera_id"] == "arri_alexa35"
