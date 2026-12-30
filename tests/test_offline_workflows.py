import shutil
import socket
import subprocess

import pytest

from filmtool.llm import LLMConfig, OpenAICompatibleClient
from filmtool.media import ingest_media, verify_media
from filmtool.project import Project
from filmtool.story import add_scene, add_shot, load_story, save_story
from filmtool.subtitles import parse_srt, load_subtitle_track, save_subtitle_track


pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not installed",
)


def test_project_workflows_run_with_python_network_sockets_disabled(tmp_path, monkeypatch):
    source = tmp_path / "local.mp4"
    subprocess.run([
        "ffmpeg", "-hide_banner", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=c=orange:s=64x36:r=10:d=1",
        "-f", "lavfi", "-i", "sine=frequency=330:duration=1",
        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", str(source),
    ], check=True)

    def deny_network(*args, **kwargs):
        raise AssertionError("network access is disabled during offline acceptance")

    monkeypatch.setattr(socket.socket, "connect", deny_network)
    monkeypatch.setattr(socket.socket, "connect_ex", deny_network)
    monkeypatch.setattr(socket, "create_connection", deny_network)

    project = Project.create(tmp_path / "offline-project", fps=10, width=64, height=36)
    screenplay = tmp_path / "scene.fountain"
    screenplay.write_text(
        "Title: Offline Scene\n\nINT. LOCAL ROOM - DAY\n\nA monitor lights up.\n",
        encoding="utf-8",
    )
    results = ingest_media(project, [source, screenplay])
    assert all(result.ok for result in results)
    assert project.add_clip(source).ok

    story = load_story(project)
    story.title = "Offline Scene"
    scene = add_scene(story, "INT. LOCAL ROOM - DAY", "A monitor lights up.")
    add_shot(story, scene.id, "Static medium shot", framing="medium")
    save_story(project, story)

    subtitles = parse_srt(
        "1\n00:00:00,000 --> 00:00:00,900\nOffline subtitle — café\n",
        language="fr",
    )
    save_subtitle_track(project, subtitles)
    project.save()

    reopened = Project.load(project.root)
    assert len(reopened.timeline.tracks[0]) == 1
    assert load_story(reopened).shots[0].description == "Static medium shot"
    assert load_subtitle_track(reopened, subtitles.id).cues[0].text == "Offline subtitle — café"
    assert all(item["status"] == "checksum_match" for item in verify_media(reopened))

    config = LLMConfig()
    assert config.enabled is False
    assert config.allow_remote is False
    skipped = OpenAICompatibleClient(config).complete("Suggest a local scene transition.")
    assert skipped.status.value == "skipped"


def test_remote_inference_requires_explicit_authorization():
    with pytest.raises(ValueError, match="allow_remote"):
        LLMConfig(enabled=True, endpoint="https://api.example.com/v1")
