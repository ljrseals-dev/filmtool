from pathlib import Path
import subprocess
import threading

import opentimelineio as otio
from filmtool.renderer import RenderCapabilities
from filmtool.render_manager import RenderManager
from filmtool.stage import StageResult


def test_part_key_includes_fingerprint():
    mgr = RenderManager(renderer=None, cache_dir=Path("/tmp"))
    k1 = mgr._part_key("h", 30, 1920, 1080, 0, 300, "ffmpeg|v6|libx264|gpu=0")
    k2 = mgr._part_key("h", 30, 1920, 1080, 0, 300, "ffmpeg|v6|h264_nvenc|gpu=1")
    assert k1 != k2, "GPU vs CPU renders must not collide in cache"


def test_part_key_deterministic():
    mgr = RenderManager(renderer=None, cache_dir=Path("/tmp"))
    k1 = mgr._part_key("h", 30, 1920, 1080, 0, 300, "fp")
    k2 = mgr._part_key("h", 30, 1920, 1080, 0, 300, "fp")
    assert k1 == k2


def test_capability_fingerprint_changes_with_vcodec():
    c1 = RenderCapabilities(backend="ffmpeg", ffmpeg_version="6.0",
                            vcodec="libx264", gpu_encode=False)
    c2 = RenderCapabilities(backend="ffmpeg", ffmpeg_version="6.0",
                            vcodec="h264_nvenc", gpu_encode=True)
    assert c1.fingerprint() != c2.fingerprint()


class _FakeRenderer:
    def __init__(self):
        self.calls = 0

    def capabilities(self):
        return RenderCapabilities(backend="test", ffmpeg_version="test")

    def render_part(self, timeline, output_path, frame_start, frame_end,
                    fps, width, height, project_dir=None):
        self.calls += 1
        Path(output_path).write_bytes(b"new-render")
        return StageResult.procedural("render", data=Path(output_path))


def _one_second_timeline():
    timeline = otio.schema.Timeline(name="export-safety")
    track = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
    track.append(otio.schema.Gap(
        duration=otio.opentime.RationalTime(24, 24)
    ))
    timeline.tracks.append(track)
    return timeline


def _two_second_timeline():
    timeline = otio.schema.Timeline(name="concat-safety")
    track = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
    track.append(otio.schema.Gap(
        duration=otio.opentime.RationalTime(48, 24)
    ))
    timeline.tracks.append(track)
    return timeline


def test_existing_export_is_preserved_without_explicit_approval(tmp_path):
    renderer = _FakeRenderer()
    output = tmp_path / "final.mp4"
    output.write_bytes(b"original")
    manager = RenderManager(renderer, tmp_path / "cache")
    result = manager.render_resumable(
        _one_second_timeline(), output, 24, 320, 180, chunk_frames=24
    )
    assert not result.ok
    assert "allow_overwrite=True" in result.error
    assert output.read_bytes() == b"original"
    assert renderer.calls == 0


def test_explicit_overwrite_uses_temporary_file_and_replaces_output(tmp_path):
    renderer = _FakeRenderer()
    output = tmp_path / "final.mp4"
    output.write_bytes(b"original")
    manager = RenderManager(renderer, tmp_path / "cache")
    result = manager.render_resumable(
        _one_second_timeline(), output, 24, 320, 180,
        chunk_frames=24, allow_overwrite=True,
    )
    assert result.ok
    assert output.read_bytes() == b"new-render"
    assert not list(tmp_path.glob(".final.*.tmp.mp4"))


def test_invalid_chunk_size_fails_before_render(tmp_path):
    renderer = _FakeRenderer()
    manager = RenderManager(renderer, tmp_path / "cache")
    result = manager.render_resumable(
        _one_second_timeline(), tmp_path / "final.mp4", 24, 320, 180,
        chunk_frames=0,
    )
    assert not result.ok
    assert "chunk_frames" in result.error
    assert renderer.calls == 0


class _RacingRenderer(_FakeRenderer):
    def __init__(self, target):
        super().__init__()
        self.target = target

    def render_part(self, timeline, output_path, frame_start, frame_end,
                    fps, width, height, project_dir=None):
        result = super().render_part(
            timeline, output_path, frame_start, frame_end,
            fps, width, height, project_dir
        )
        self.target.write_bytes(b"created-during-render")
        return result


def test_output_created_during_render_is_not_clobbered(tmp_path):
    output = tmp_path / "final.mp4"
    renderer = _RacingRenderer(output)
    manager = RenderManager(renderer, tmp_path / "cache")
    result = manager.render_resumable(
        _one_second_timeline(), output, 24, 320, 180, chunk_frames=24
    )
    assert not result.ok
    assert output.read_bytes() == b"created-during-render"


class _RaisingRenderer(_FakeRenderer):
    def render_part(self, *args, **kwargs):
        self.calls += 1
        raise RuntimeError("synthetic renderer failure")


def test_renderer_exception_is_reported_and_part_temp_is_removed(tmp_path):
    renderer = _RaisingRenderer()
    cache = tmp_path / "cache"
    manager = RenderManager(renderer, cache)
    result = manager.render_resumable(
        _one_second_timeline(), tmp_path / "final.mp4", 24, 320, 180,
        chunk_frames=24,
    )
    assert not result.ok
    assert "synthetic renderer failure" in result.error
    assert not list(cache.glob(".*.tmp.mp4"))
    assert not (tmp_path / "final.mp4").exists()


def test_pre_cancelled_render_does_not_call_renderer(tmp_path):
    renderer = _FakeRenderer()
    event = threading.Event()
    event.set()
    manager = RenderManager(renderer, tmp_path / "cache")
    result = manager.render_resumable(
        _one_second_timeline(), tmp_path / "final.mp4", 24, 320, 180,
        cancel_event=event,
    )
    assert result.status.value == "skipped"
    assert "cancelled" in result.reason
    assert renderer.calls == 0


def test_concat_manifest_is_unique_and_removed_after_success(tmp_path, monkeypatch):
    renderer = _FakeRenderer()
    cache = tmp_path / "cache"
    manager = RenderManager(renderer, cache)
    output = tmp_path / "final.mp4"

    def fake_ffmpeg(command, **kwargs):
        manifest = Path(command[command.index("-i") + 1])
        assert manifest.is_file()
        Path(command[-1]).write_bytes(b"assembled")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("filmtool.render_manager.subprocess.run", fake_ffmpeg)
    result = manager.render_resumable(
        _two_second_timeline(), output, 24, 320, 180, chunk_frames=24
    )
    assert result.ok, result.error
    assert output.read_bytes() == b"assembled"
    assert renderer.calls == 2
    assert not list(cache.glob("concat_*.txt"))
    assert not list(cache.glob(".*.tmp.mp4"))


def test_concat_failure_removes_manifest_and_temporary_output(tmp_path, monkeypatch):
    renderer = _FakeRenderer()
    cache = tmp_path / "cache"
    manager = RenderManager(renderer, cache)

    def fail_ffmpeg(command, **kwargs):
        raise subprocess.CalledProcessError(1, command, stderr="synthetic concat failure")

    monkeypatch.setattr("filmtool.render_manager.subprocess.run", fail_ffmpeg)
    result = manager.render_resumable(
        _two_second_timeline(), tmp_path / "final.mp4", 24, 320, 180,
        chunk_frames=24,
    )
    assert not result.ok
    assert "synthetic concat failure" in result.error
    assert not list(cache.glob("concat_*.txt"))
    assert not list(cache.glob(".*.tmp.mp4"))
    assert not list(tmp_path.glob(".final.*.tmp.mp4"))
    assert not (tmp_path / "final.mp4").exists()
