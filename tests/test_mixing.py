"""M4 acceptance: multitrack mix and mastering chain."""
import json
import math
import shutil
import struct
import subprocess

import opentimelineio as otio
import pytest

from filmtool.audio import AudioChain, FilterNode
from filmtool.flattener import flatten_timeline
from filmtool.mixing import set_chain
from filmtool.mixer import ChannelStrip, MixerState, Send, set_mixer
from filmtool.renderer import FFmpegRenderer

from test_flattener import FPS, clip, make, render, timeline


def gain(db):
    return AudioChain([FilterNode("volume", {"volume": f"{db}dB"})])


def with_audio_track(video_clip, audio_clip):
    tl = timeline([video_clip])
    track = otio.schema.Track(kind=otio.schema.TrackKind.Audio)
    track.append(audio_clip)
    tl.tracks.append(track)
    return tl


def decoded_audio(path):
    """Decode AAC to packed float PCM and reject malformed/non-finite output."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    audio = [stream for stream in streams if stream.get("codec_type") == "audio"]
    assert audio, "export has no decodable audio stream"
    assert audio[0]["codec_name"] == "aac"
    assert audio[0]["sample_rate"] == "48000"
    decoded = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0",
         "-ac", "2", "-ar", "48000", "-f", "f32le", "-acodec",
         "pcm_f32le", "pipe:1"],
        capture_output=True, check=True,
    ).stdout
    assert len(decoded) >= 4 and len(decoded) % 4 == 0
    samples = (value[0] for value in struct.iter_unpack("<f", decoded))
    values = list(samples)
    assert all(math.isfinite(value) for value in values), "decoded PCM contains NaN/Inf"
    return values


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
def test_audio_track_renders_and_aac_decodes_to_finite_samples(tmp_path):
    red = make(tmp_path / "red.mp4", "red")
    tl = with_audio_track(clip(red, 0, 2), clip(red, 0, 3))
    set_chain(tl.tracks[1], gain(-3))
    out = render(tl, tmp_path / "out.mp4", 0, 30)
    samples = decoded_audio(out)
    assert max(abs(value) for value in samples) > 1e-5


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_silent_video_timeline_exports_decodable_finite_silence(tmp_path):
    silent = tmp_path / "silent.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         f"color=c=black:s=64x36:r={FPS}:d=2", "-an", "-c:v",
         "libx264", "-pix_fmt", "yuv420p", str(silent)],
        check=True,
    )
    tl = timeline([clip(silent, 0, 2)])
    graph = flatten_timeline(tl, FPS, 64, 36).filter_complex
    assert "loudnorm" not in graph
    out = FFmpegRenderer(prefer_gpu=False).render_part(
        tl, tmp_path / "silent-export.mp4", 0, 20, FPS, 64, 36)
    assert out.ok, out.error
    samples = decoded_audio(tmp_path / "silent-export.mp4")
    assert max(abs(value) for value in samples) < 1e-4


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_audio_only_timeline_exports_decodable_audio(tmp_path):
    source = tmp_path / "tone.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=2", "-c:a", "pcm_s16le", str(source)],
        check=True,
    )
    tl = otio.schema.Timeline(name="audio-only")
    track = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)
    track.append(clip(source, 0, 2))
    tl.tracks.append(track)
    result = FFmpegRenderer(prefer_gpu=False).render_part(
        tl, tmp_path / "audio-only.mp4", 0, 20, FPS, 64, 36)
    assert result.ok, result.error
    samples = decoded_audio(tmp_path / "audio-only.mp4")
    assert max(abs(value) for value in samples) > 1e-5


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



def test_project_mixer_fader_pan_and_master_are_in_render_graph():
    video = clip("picture-with-audio.mp4", 0, 2)
    music = clip("music.wav", 0, 2)
    tl = with_audio_track(video, music)
    tl.tracks[1].name = "Music"
    state = MixerState()
    state.add_channel(ChannelStrip("master", "Master", kind="master"))
    state.add_channel(ChannelStrip(
        "music", "Music", kind="music", source_track="Music",
        gain_db=-6.0, pan=-1.0, output_id="master",
    ))
    set_mixer(tl, state)
    graph = flatten_timeline(tl, FPS, 64, 36).filter_complex
    assert "volume=-6dB" in graph
    assert "pan=stereo|c0=0*c0|c1=1*c1" in graph
    assert "[aout]" in graph


def test_project_mixer_sends_and_submix_route_to_master():
    video = clip("picture-with-audio.mp4", 0, 2)
    music = clip("music.wav", 0, 2)
    tl = with_audio_track(video, music)
    tl.tracks[1].name = "Music"
    state = MixerState()
    state.add_channel(ChannelStrip("master", "Master", kind="master"))
    state.add_channel(ChannelStrip(
        "bus", "Music Bus", kind="submix", output_id="master",
    ))
    channel = ChannelStrip(
        "music", "Music", kind="music", source_track="Music",
        output_id="bus", sends=[Send("master", -18.0, pre_fader=True)],
    )
    state.add_channel(channel)
    set_mixer(tl, state)
    graph = flatten_timeline(tl, FPS, 64, 36).filter_complex
    assert "volume=-18dB" in graph
    assert "amix=inputs=3" in graph
    assert graph.index("mixer_send_pre_") < graph.index("mixer_fader_")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_project_mixer_fader_changes_decoded_render_level(tmp_path):
    source = tmp_path / "mix-tone.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=2", "-c:a", "pcm_s16le", str(source)],
        check=True,
    )
    def make_timeline(with_mixer):
        tl = otio.schema.Timeline(name="mixer-render")
        track = otio.schema.Track(name="Music", kind=otio.schema.TrackKind.Audio)
        track.append(clip(source, 0, 2))
        tl.tracks.append(track)
        if with_mixer:
            state = MixerState()
            state.add_channel(ChannelStrip("master", "Master", kind="master"))
            state.add_channel(ChannelStrip(
                "music", "Music", kind="music", source_track="Music",
                gain_db=-6.0, output_id="master",
            ))
            set_mixer(tl, state)
        return tl

    baseline = make_timeline(False)
    mixed = make_timeline(True)
    baseline_path = tmp_path / "baseline.mp4"
    mixed_path = tmp_path / "mixed.mp4"
    for tl, path in ((baseline, baseline_path), (mixed, mixed_path)):
        result = FFmpegRenderer(prefer_gpu=False).render_part(
            tl, path, 0, 20, FPS, 64, 36)
        assert result.ok, result.error
    base_samples = decoded_audio(baseline_path)
    mixed_samples = decoded_audio(mixed_path)
    base_rms = math.sqrt(sum(x * x for x in base_samples) / len(base_samples))
    mixed_rms = math.sqrt(sum(x * x for x in mixed_samples) / len(mixed_samples))
    assert mixed_rms / base_rms == pytest.approx(10 ** (-6 / 20), abs=0.06)



def test_project_mixer_insert_order_and_post_fader_send():
    video = clip("picture-with-audio.mp4", 0, 2)
    music = clip("music.wav", 0, 2)
    tl = with_audio_track(video, music)
    tl.tracks[1].name = "Music"
    state = MixerState()
    state.add_channel(ChannelStrip("master", "Master", kind="master"))
    state.add_channel(ChannelStrip("fx", "FX Bus", kind="submix", output_id="master"))
    state.add_channel(ChannelStrip(
        "music", "Music", kind="music", source_track="Music",
        output_id="master", gain_db=-3.0,
        inserts=[
            {"name": "equalizer", "params": {"f": "1000", "t": "q", "w": "1", "g": "2"}},
            {"name": "acompressor", "params": {"threshold": "-18dB", "ratio": "2"}},
        ],
        sends=[Send("fx", -12.0, pre_fader=False)],
    ))
    set_mixer(tl, state)
    graph = flatten_timeline(tl, FPS, 64, 36).filter_complex
    eq = graph.index("equalizer=")
    comp = graph.index("acompressor=")
    fader = graph.index("mixer_fader_")
    send = graph.index("mixer_send_post_")
    assert eq < comp < fader < send


def test_project_mixer_mute_is_exact_volume_zero():
    video = clip("picture-with-audio.mp4", 0, 2)
    music = clip("music.wav", 0, 2)
    tl = with_audio_track(video, music)
    tl.tracks[1].name = "Music"
    state = MixerState()
    state.add_channel(ChannelStrip("master", "Master", kind="master"))
    state.add_channel(ChannelStrip(
        "music", "Music", kind="music", source_track="Music",
        muted=True, output_id="master",
    ))
    set_mixer(tl, state)
    graph = flatten_timeline(tl, FPS, 64, 36).filter_complex
    assert "volume=0" in graph
