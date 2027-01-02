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


def test_perspective_camera_projection_and_frustum():
    from filmtool.cinematography import CameraModel, project_point, projection_matrix
    camera = CameraModel(36, 24, 50, near=0.1, far=100)
    center = project_point(camera, CameraPose((0, 0, 0)), (0, 0, -10))
    edge = project_point(camera, CameraPose((0, 0, 0)), (3.6, 0, -10))
    outside = project_point(camera, CameraPose((0, 0, 0)), (10, 0, -10))
    assert center["visible_in_frustum"] is True
    assert center["u"] == pytest.approx(0.5)
    assert edge["x_ndc"] == pytest.approx(1.0)
    assert outside["visible_in_frustum"] is False
    assert len(projection_matrix(camera)) == 4


def test_orthographic_projection_does_not_depend_on_depth():
    from filmtool.cinematography import CameraModel, project_point
    camera = CameraModel(36, 24, 50, near=0.1, far=100,
                         projection="orthographic", orthographic_height=10)
    a = project_point(camera, CameraPose((0, 0, 0)), (2.5, 0, -2))
    b = project_point(camera, CameraPose((0, 0, 0)), (2.5, 0, -20))
    assert a["x_ndc"] == pytest.approx(b["x_ndc"])
    assert a["visible_in_frustum"] is True


def test_camera_space_and_view_matrix():
    from filmtool.cinematography import camera_space_point, view_matrix
    pose = CameraPose((1, 2, 3))
    assert camera_space_point(pose, (1, 2, -7)) == pytest.approx((0, 0, -10))
    matrix = view_matrix(pose)
    assert len(matrix) == 4 and matrix[0][3] == pytest.approx(-1)


def test_look_at_pose_points_camera_forward_to_target():
    from filmtool.cinematography import look_at_pose, camera_space_point
    pose = look_at_pose((0, 0, 0), (0, 0, -5))
    assert camera_space_point(pose, (0, 0, -5)) == pytest.approx((0, 0, -5))


def test_handheld_pose_is_seeded_and_bounded():
    from filmtool.cinematography import deterministic_handheld_pose
    base = CameraPose((0, 0, 0))
    a = deterministic_handheld_pose(base, 1.25, seed=42)
    b = deterministic_handheld_pose(base, 1.25, seed=42)
    assert a == b
    assert all(abs(v) <= 0.015 for v in a.position)


def test_camera_setup_otio_metadata_round_trip():
    import opentimelineio as otio
    from filmtool.cinematography import attach_clip_camera_setup, read_clip_camera_setup
    clip = otio.schema.Clip(name="shot")
    attach_clip_camera_setup(clip, {"camera_id": "arri_alexa35", "focal_length_mm": 35})
    text = otio.adapters.write_to_string(clip, "otio_json")
    loaded = otio.adapters.read_from_string(text, "otio_json")
    assert read_clip_camera_setup(loaded)["focal_length_mm"] == 35


def test_camera_model_rejects_invalid_projection():
    from filmtool.cinematography import CameraModel
    with pytest.raises(ValueError):
        CameraModel(36, 24, 50, projection="fisheye")


def test_project_camera_setup_survives_real_project_save_load(tmp_path):
    from filmtool.project import Project
    project = Project.create(tmp_path / "camera-project", name="Camera test")
    set_project_camera_setup(project, {"camera_id": "arri_alexa35", "focal_length_mm": 40})
    project.save()
    loaded = Project.load(project.root)
    assert loaded.metadata["camera_setup"]["focal_length_mm"] == 40


def test_dolly_and_orbit_pose_are_deterministic():
    from filmtool.cinematography import dolly_pose, orbit_pose
    base = CameraPose((0, 0, 0))
    assert dolly_pose(base, 2).position == pytest.approx((0, 0, -2))
    orbit = orbit_pose((0, 0, 0), 10, 0, 0)
    assert orbit.position == pytest.approx((0, 0, 10))
    from filmtool.cinematography import camera_space_point
    assert camera_space_point(orbit, (0, 0, 0))[2] < 0


def test_stage_result_marks_camera_plan_as_not_rendered():
    from filmtool.cinematography import camera_plan_stage_result
    result = camera_plan_stage_result(plan_shot("wide", subject="coast"))
    assert result.ok
    assert result.metadata["renderer_executed"] is False
    assert result.metadata["capability"] == "PLANNING_ONLY"


def test_project_camera_setup_api_is_backward_compatible(tmp_path):
    from filmtool.project import Project
    project = Project.create(tmp_path / "camera-api", name="Legacy-safe")
    assert project.get_camera_setup() is None
    project.set_camera_setup({"camera_id": "sony_venice2", "focal_length_mm": 50})
    assert project.get_camera_setup()["camera_id"] == "sony_venice2"
    project.save()
    reopened = Project.load(project.root)
    assert reopened.get_camera_setup()["focal_length_mm"] == 50


def test_perspective_projection_honors_explicit_viewport_aspect():
    from filmtool.cinematography import CameraModel, project_point
    camera = CameraModel(36, 24, 50)
    wide_viewport = project_point(camera, CameraPose((0, 0, 0)),
                                  (3.6, 0, -10), aspect_ratio=2.0)
    assert wide_viewport["x_ndc"] == pytest.approx(0.75)


def test_camera_renderer_adapter_fails_closed_without_3d_backend(tmp_path):
    from filmtool.cinematography import CameraModel, CameraRendererAdapter
    from filmtool.stage import StageStatus
    adapter = CameraRendererAdapter()
    assert adapter.capabilities()["available"] is False
    result = adapter.render(scene={}, camera=CameraModel(36, 24, 50),
                             pose=CameraPose((0, 0, 0)), output_path=tmp_path / "scene.mp4")
    assert result.status is StageStatus.SKIPPED
    assert not (tmp_path / "scene.mp4").exists()


def test_camera_renderer_adapter_rejects_backend_without_evidence(tmp_path):
    from filmtool.cinematography import CameraModel, CameraRendererAdapter
    class UnverifiedBackend:
        def camera_capabilities(self):
            return {"supports_3d": True}
        def render_camera_scene(self, **kwargs):
            raise AssertionError("must not be called without evidence")
    adapter = CameraRendererAdapter(UnverifiedBackend())
    result = adapter.render(scene={}, camera=CameraModel(36, 24, 50),
                             pose=CameraPose((0, 0, 0)), output_path=tmp_path / "scene.mp4")
    assert result.status.value == "skipped"


def test_camera_truck_pedestal_pan_and_tilt_helpers():
    from filmtool.cinematography import translate_camera, pan_tilt_roll, camera_space_point
    pose = CameraPose((0, 0, 0))
    moved = translate_camera(pose, right=2, up=3, forward=4)
    assert moved.position == pytest.approx((2, 3, -4))
    turned = pan_tilt_roll(pose, pan_degrees=90)
    point = camera_space_point(turned, (0, 0, -10))
    assert abs(point[0]) > 9.9


def test_composition_guide_places_subject_away_from_negative_space():
    from filmtool.cinematography import composition_guide
    guide = composition_guide(negative_space="right", headroom=0.12, lead_room="right")
    assert guide["subject_anchor"]["u"] == pytest.approx(1/3)
    assert guide["headroom_fraction"] == pytest.approx(0.12)
    with pytest.raises(ValueError):
        composition_guide(headroom=0.8)
