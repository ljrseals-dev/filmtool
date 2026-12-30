"""M1 acceptance: multi-track compositing and dissolves."""
import shutil
import subprocess

import opentimelineio as otio
import pytest

from filmtool.flattener import flatten_timeline
from filmtool.renderer import FFmpegRenderer

FPS = 10


def t(seconds):
    return otio.opentime.RationalTime(int(seconds * FPS), FPS)


def clip(path, start, dur):
    return otio.schema.Clip(
        media_reference=otio.schema.ExternalReference(target_url=str(path)),
        source_range=otio.opentime.TimeRange(start_time=t(start), duration=t(dur)),
    )


def timeline(*tracks):
    tl = otio.schema.Timeline()
    for children in tracks:
        track = otio.schema.Track(kind=otio.schema.TrackKind.Video)
        for child in children:
            track.append(child)
        tl.tracks.append(track)
    return tl


def make(path, color):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         f"color=c={color}:s=64x36:r={FPS}:d=40", "-f", "lavfi", "-i",
         "sine=duration=40", "-shortest", str(path)], check=True)
    return path


def pixel(video, seconds):
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(seconds), "-i", str(video),
         "-frames:v", "1", "-vf", "scale=1:1", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-"], check=True, capture_output=True).stdout
    return tuple(out[:3])


def render(tl, out, start, end):
    result = FFmpegRenderer(prefer_gpu=False).render_part(
        tl, out, start, end, FPS, 64, 36)
    assert result.ok, result.error
    return out


pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def test_upper_gap_shows_lower_track(tmp_path):
    red = make(tmp_path / "red.mp4", "red")
    blue = make(tmp_path / "blue.mp4", "blue")
    tl = timeline(
        [clip(red, 0, 4)],
        [otio.schema.Gap(duration=t(2)), clip(blue, 0, 1)],
    )
    out = render(tl, tmp_path / "out.mp4", 0, 40)
    assert pixel(out, 1.0)[0] > 200  # gap: lower track visible
    assert pixel(out, 2.5)[2] > 200  # upper clip covers it
    assert pixel(out, 3.5)[0] > 200  # shorter upper track does not freeze


def test_dissolve_offset_and_duration(tmp_path):
    red = make(tmp_path / "red.mp4", "red")
    blue = make(tmp_path / "blue.mp4", "blue")
    dissolve = otio.schema.Transition(
        transition_type="SMPTE_Dissolve", in_offset=t(0.5), out_offset=t(0.5))
    tl = timeline([clip(red, 1, 3), dissolve, clip(blue, 1, 3)])
    assert "acrossfade" in flatten_timeline(tl, FPS, 64, 36).filter_complex
    out = render(tl, tmp_path / "out.mp4", 0, 60)
    assert pixel(out, 2.0)[0] > 200
    mid = pixel(out, 3.0)
    assert 60 < mid[0] < 200 and 60 < mid[2] < 200
    assert pixel(out, 5.5)[2] > 200  # duration preserved


def test_later_chunk_starts_at_its_frame(tmp_path):
    red = make(tmp_path / "red.mp4", "red")
    blue = make(tmp_path / "blue.mp4", "blue")
    tl = timeline([clip(red, 0, 2), clip(blue, 0, 2)])
    out = render(tl, tmp_path / "chunk.mp4", 20, 40)
    assert pixel(out, 0.5)[2] > 200



def test_hidden_video_track_is_not_composited_but_audio_remains_routed(tmp_path):
    red = make(tmp_path / "visible-red.mp4", "red")
    blue = make(tmp_path / "hidden-blue.mp4", "blue")
    tl = timeline([clip(red, 0, 4)], [clip(blue, 0, 4)])
    tl.tracks[1].metadata["filmtool"] = {"visible": False}
    graph = flatten_timeline(tl, FPS, 64, 36).filter_complex
    assert "nullsink" in graph
    assert "amix=inputs=2" in graph


def test_hidden_upper_track_renders_lower_video(tmp_path):
    red = make(tmp_path / "visible-red.mp4", "red")
    blue = make(tmp_path / "hidden-blue.mp4", "blue")
    tl = timeline([clip(red, 0, 4)], [clip(blue, 0, 4)])
    tl.tracks[1].metadata["filmtool"] = {"visible": False}
    out = render(tl, tmp_path / "hidden-upper.mp4", 0, 20)
    sample = pixel(out, 1.0)
    assert sample[0] > sample[2] + 80


def test_all_hidden_video_tracks_render_black(tmp_path):
    red = make(tmp_path / "hidden-red.mp4", "red")
    blue = make(tmp_path / "hidden-blue.mp4", "blue")
    tl = timeline([clip(red, 0, 4)], [clip(blue, 0, 4)])
    for track in tl.tracks:
        track.metadata["filmtool"] = {"visible": False}
    out = render(tl, tmp_path / "all-hidden.mp4", 0, 20)
    sample = pixel(out, 1.0)
    assert max(sample) < 30



def test_hidden_lower_track_keeps_visible_upper_track_composited(tmp_path):
    red = make(tmp_path / "hidden-red.mp4", "red")
    blue = make(tmp_path / "visible-blue.mp4", "blue")
    tl = timeline([clip(red, 0, 4)], [clip(blue, 0, 4)])
    tl.tracks[0].metadata["filmtool"] = {"visible": False}
    out = render(tl, tmp_path / "hidden-lower.mp4", 0, 20)
    sample = pixel(out, 1.0)
    assert sample[2] > sample[0] + 80
