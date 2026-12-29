import shutil
import subprocess

import pytest

from filmtool.project import Project
from filmtool.renderer import FFmpegRenderer

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not installed",
)


def test_renderer_produces_a_real_preview_frame(tmp_path):
    project = Project.create(tmp_path / "preview-project", fps=10, width=64, height=36)
    source = tmp_path / "source.mp4"
    subprocess.run([
        "ffmpeg", "-hide_banner", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=c=blue:s=64x36:r=10:d=1",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", str(source),
    ], check=True)
    assert project.add_clip(source).ok

    renderer = FFmpegRenderer(prefer_gpu=False)
    preview = tmp_path / "preview.mp4"
    result = renderer.render_part(
        project.timeline, preview, 0, 1, project.fps,
        project.width, project.height, project_dir=project.root,
    )
    assert result.ok, result.error
    assert preview.is_file() and preview.stat().st_size > 0

    frame = tmp_path / "preview.png"
    subprocess.run([
        "ffmpeg", "-hide_banner", "-v", "error", "-y",
        "-i", str(preview), "-frames:v", "1", str(frame),
    ], check=True)
    assert frame.is_file() and frame.stat().st_size > 0
