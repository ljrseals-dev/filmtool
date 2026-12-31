import json

import pytest

from filmtool.sprite_sim import run_sprite_generation_simulation


def test_offline_sprite_simulation_writes_atlas_depth_and_truthful_telemetry(tmp_path):
    pytest.importorskip("PIL")
    result = run_sprite_generation_simulation(
        tmp_path / "sim", frame_count=8, fps=8, columns=4, cell_size=96
    )
    output = tmp_path / "sim"
    assert (output / "sprite_atlas.png").is_file()
    assert (output / "sprite_atlas.json").is_file()
    assert (output / "depth_preview.png").is_file()
    assert (output / "pose_frames.json").is_file()
    telemetry = json.loads((output / "telemetry.json").read_text())
    assert telemetry["mode"] == "offline_synthetic_simulation"
    assert telemetry["backend"] == "pillow_cpu"
    assert telemetry["hardware_acceleration"] is False
    assert telemetry["camera_connected"] is False
    assert telemetry["frame_count"] == 8
    assert result["telemetry"]["measured_processing_fps"] > 0


def test_simulation_refuses_overwrite_and_invalid_limits(tmp_path):
    pytest.importorskip("PIL")
    target = tmp_path / "sim"
    run_sprite_generation_simulation(target, frame_count=4, cell_size=64)
    with pytest.raises(FileExistsError):
        run_sprite_generation_simulation(target, frame_count=4, cell_size=64)
    with pytest.raises(ValueError, match="frame_count"):
        run_sprite_generation_simulation(tmp_path / "bad", frame_count=1)


def test_simulation_honours_cancellation_before_render(tmp_path):
    result = run_sprite_generation_simulation(
        tmp_path / "cancelled", frame_count=8, cell_size=64,
        cancelled=lambda: True,
    )
    assert result["cancelled"] is True
    assert result["frames_generated"] == 0


def test_default_worker_executes_sprite_simulation_job(tmp_path):
    pytest.importorskip("PIL")
    from filmtool.job_worker import JobWorker, build_default_handlers
    from filmtool.jobs import JobQueue

    inputs = tmp_path / "inputs"
    inputs.mkdir()
    output = tmp_path / "outputs"
    queue = JobQueue(tmp_path / "jobs.sqlite3")
    job = queue.submit(
        "pose.simulate_sprite_generation",
        {"output_name": "worker-sim", "frame_count": 4, "fps": 4,
         "columns": 2, "cell_size": 64},
    )
    handlers = build_default_handlers(allowed_input_roots=[str(inputs)], output_root=str(output))
    assert "pose.simulate_sprite_generation" in handlers
    worker = JobWorker(queue, "sprite-worker", handlers)
    assert worker.run_once()
    saved = queue.get(job["id"])
    assert saved["status"] == "succeeded"
    assert saved["result"]["telemetry"]["mode"] == "offline_synthetic_simulation"
    assert (output / "worker-sim" / "sprite_atlas.png").is_file()
