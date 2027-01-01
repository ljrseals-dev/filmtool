"""Render manager, proxies and CLI against real FFmpeg."""
import json
import shutil
import subprocess

import pytest

from filmtool.cli import main
from filmtool.project import Project
from filmtool.render_manager import RenderManager
from filmtool.renderer import FFmpegRenderer

from test_flattener import FPS, clip, make, pixel, timeline

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def test_chunked_render_and_cache(tmp_path):
    red = make(tmp_path / "red.mp4", "red")
    blue = make(tmp_path / "blue.mp4", "blue")
    tl = timeline([clip(red, 0, 2), clip(blue, 0, 2)])
    manager = RenderManager(FFmpegRenderer(prefer_gpu=False), tmp_path / "cache")
    out = tmp_path / "out.mp4"
    for pass_number in range(2):  # the second pass reuses the cached parts
        result = manager.render_resumable(
            tl, out, FPS, 64, 36, chunk_frames=15,
            allow_overwrite=(pass_number == 1),
        )
        assert result.ok, result.error
    assert len(list((tmp_path / "cache").glob("part_*.mp4"))) == 3
    assert pixel(out, 0.5)[0] > 200
    assert pixel(out, 3.5)[2] > 200

    # Validate the actual assembled deliverable, not only the intermediate
    # render result: both streams must survive chunk concatenation and timing
    # must remain within one encoded frame of the four-second OTIO timeline.
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-count_frames",
            "-show_entries", "stream=codec_type,nb_read_frames",
            "-show_entries", "format=duration",
            "-of", "json", str(out),
        ],
        check=True, capture_output=True, text=True,
    )
    metadata = json.loads(probe.stdout)
    streams = metadata["streams"]
    video = next(stream for stream in streams if stream["codec_type"] == "video")
    assert int(video["nb_read_frames"]) == 40
    assert any(stream["codec_type"] == "audio" for stream in streams)
    assert abs(float(metadata["format"]["duration"]) - 4.0) <= 1 / FPS


def test_proxies_include_timeline_media(tmp_path):
    project = Project.create(tmp_path / "p", fps=FPS)
    red = make(project.root / "media" / "red.mp4", "red")
    project.timeline.tracks[0].append(clip(red, 0, 1))
    results = project.generate_proxies(scale=32)
    assert [r.ok for r in results] == [True]
    assert (project.root / project.media["red"].proxy_path).exists()


def test_cli_project_commands(tmp_path, capsys):
    root = str(tmp_path / "p")
    for argv in (["project", "init", root], ["project", "open", root],
                 ["project", "status", root], ["capabilities"]):
        main(argv)
    assert "timeline_hash" in capsys.readouterr().out
