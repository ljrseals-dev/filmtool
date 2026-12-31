"""Real-media acceptance for linked A/V timeline offsets and FFmpeg export."""
import json
import shutil
import subprocess

import opentimelineio as otio
import pytest

from filmtool.linked import link_av
from filmtool.project import Project
from filmtool.renderer import FFmpegRenderer
from filmtool.editor import timeline_inventory
from filmtool.timeline_session import TimelineSession


pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="FFmpeg and FFprobe are required for linked-media acceptance",
)


def _run(*args):
    subprocess.run(args, check=True, capture_output=True, text=True)


def test_linked_move_exports_expected_video_frames_and_audio_offset(tmp_path):
    video_path = tmp_path / "picture.mp4"
    audio_path = tmp_path / "tone.wav"
    _run(
        "ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
        "color=c=blue:s=64x36:r=24:d=2", "-an", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", str(video_path),
    )
    _run(
        "ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
        "sine=frequency=440:sample_rate=48000:duration=2",
        "-c:a", "pcm_s16le", str(audio_path),
    )

    project = Project.create(tmp_path / "linked-render-project", fps=24, width=64, height=36)
    video_track = project.timeline.tracks[0]
    video_track.append(otio.schema.Clip(
        name="picture",
        media_reference=otio.schema.ExternalReference(target_url=str(video_path)),
        source_range=otio.opentime.TimeRange(
            otio.opentime.RationalTime(0, 24), otio.opentime.RationalTime(48, 24)
        ),
    ))
    video_track.append(otio.schema.Gap(duration=otio.opentime.RationalTime(60, 24)))
    audio_track = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)
    audio_track.append(otio.schema.Gap(duration=otio.opentime.RationalTime(12, 24)))
    audio_track.append(otio.schema.Clip(
        name="tone",
        media_reference=otio.schema.ExternalReference(target_url=str(audio_path)),
        source_range=otio.opentime.TimeRange(
            otio.opentime.RationalTime(0, 24), otio.opentime.RationalTime(48, 24)
        ),
    ))
    audio_track.append(otio.schema.Gap(duration=otio.opentime.RationalTime(60, 24)))
    project.timeline.tracks.append(audio_track)
    project.save()

    video_id, audio_id = [entry.clip_id for entry in timeline_inventory(project)]
    link_av(project, video_id, audio_id)
    TimelineSession(project).apply("move_linked_av", video_id, 10)

    output = tmp_path / "linked-av-export.mp4"
    result = FFmpegRenderer(prefer_gpu=False).render_part(
        project.timeline, output, 0, 130, 24, 64, 36, project_dir=project.root
    )
    assert result.ok, result.error
    assert output.is_file() and output.stat().st_size > 0

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-count_frames", "-show_entries",
         "stream=codec_type,nb_read_frames,duration", "-of", "json", str(output)],
        check=True, capture_output=True, text=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    video_stream = next(stream for stream in streams if stream["codec_type"] == "video")
    audio_stream = next(stream for stream in streams if stream["codec_type"] == "audio")
    assert int(video_stream["nb_read_frames"]) == 130
    assert float(video_stream["duration"]) >= 130 / 24 - 0.05
    assert float(audio_stream["duration"]) >= 130 / 24 - 0.1

    decoded = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(output), "-map", "0:a:0",
         "-ac", "1", "-ar", "48000", "-f", "f32le", "pipe:1"],
        check=True, capture_output=True,
    ).stdout
    import array
    samples = array.array("f")
    samples.frombytes(decoded)
    assert len(samples) >= 130 * 2000
    # Audio begins at frame 22 (22/24 seconds); before that the mix is silent.
    before_audio = samples[: int(0.80 * 48000)]
    active_audio = samples[int(1.05 * 48000): int(1.45 * 48000)]
    assert max((abs(value) for value in before_audio), default=0.0) < 0.01
    assert max((abs(value) for value in active_audio), default=0.0) > 0.02
