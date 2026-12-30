"""M4 acceptance: multitrack mix and mastering chain."""
import shutil

import opentimelineio as otio
import pytest

from filmtool.audio import AudioChain, FilterNode
from filmtool.flattener import flatten_timeline
from filmtool.mixing import set_chain

from test_flattener import FPS, clip, make, render, timeline


def gain(db):
    return AudioChain([FilterNode("volume", {"volume": f"{db}dB"})])


def with_audio_track(video_clip, audio_clip):
    tl = timeline([video_clip])
    track = otio.schema.Track(kind=otio.schema.TrackKind.Audio)
    track.append(audio_clip)
    tl.tracks.append(track)
    return tl


def test_two_gains_mix_and_loudnorm():
    a, b = clip("a.mp4", 0, 2), clip("b.wav", 0, 2)
    set_chain(a, gain(-6))
    set_chain(b, gain(3))
    tl = with_audio_track(a, b)
    # Loudness normalization is explicit: silent timelines must not receive
    # an implicit loudnorm filter that can generate NaN samples in FFmpeg.
    set_chain(tl, AudioChain([FilterNode("loudnorm", {})]), key="master_chain")
    graph = flatten_timeline(tl, FPS, 64, 36).filter_complex
    for text in ("volume=volume=-6dB", "volume=volume=3dB", "amix", "loudnorm"):
        assert text in graph
    assert graph.index("amix") < graph.index("loudnorm")


def test_track_mute_and_solo_are_applied_to_mix():
    video = clip("picture-with-audio.mp4", 0, 2)
    audio = clip("music.wav", 0, 2)
    tl = with_audio_track(video, audio)
    tl.tracks[1].metadata["filmtool"] = {"muted": True}
    muted_graph = flatten_timeline(tl, FPS, 64, 36).filter_complex
    assert "volume=0" in muted_graph

    tl.tracks[0].metadata["filmtool"] = {"solo": True}
    tl.tracks[1].metadata["filmtool"] = {}
    solo_graph = flatten_timeline(tl, FPS, 64, 36).filter_complex
    assert "volume=0" in solo_graph


def test_malformed_track_audio_state_fails_closed():
    tl = with_audio_track(clip("picture.mp4", 0, 2), clip("music.wav", 0, 2))
    tl.tracks[1].metadata["filmtool"] = {"muted": "false"}
    with pytest.raises(ValueError, match="must be booleans"):
        flatten_timeline(tl, FPS, 64, 36)


def test_unsafe_chain_rejected():
    c = clip("a.mp4", 0, 1)
    set_chain(c, AudioChain([FilterNode("amovie", {"filename": "x"})]))
    with pytest.raises(ValueError):
        flatten_timeline(timeline([c]), FPS, 64, 36)
    set_chain(c, gain("0;anullsrc"))
    with pytest.raises(ValueError):
        flatten_timeline(timeline([c]), FPS, 64, 36)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_audio_track_renders(tmp_path):
    red = make(tmp_path / "red.mp4", "red")
    tl = with_audio_track(clip(red, 0, 2), clip(red, 0, 3))
    set_chain(tl.tracks[1], gain(-3))
    assert render(tl, tmp_path / "out.mp4", 0, 30).stat().st_size > 0



def test_audio_only_solo_track_does_not_create_empty_video_audio_input():
    tl = otio.schema.Timeline(name="audio-only")
    track = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)
    track.append(clip("music.wav", 0, 2))
    track.metadata["filmtool"] = {"solo": True}
    tl.tracks.append(track)
    graph = flatten_timeline(tl, FPS, 64, 36).filter_complex
    assert "volume=0[vchain0]" in graph
    assert "amix=inputs=2" in graph
    assert "[s0_0a]" in graph
