"""M8 acceptance: capability honesty and hardware encoder fallback."""
import shutil

import pytest

from filmtool import renderer
from filmtool.flattener import flatten_timeline

from test_flattener import FPS, clip, timeline

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


@pytest.mark.parametrize("works", [True, False])
def test_capabilities_follow_the_probe(monkeypatch, works):
    monkeypatch.setattr(renderer, "_nvenc_works", lambda _: works)
    monkeypatch.setattr(renderer, "_qsv_works", lambda _: False)
    monkeypatch.setattr(renderer, "_amf_works", lambda _: False)
    monkeypatch.setattr(renderer, "_videotoolbox_works", lambda _: False)
    monkeypatch.setattr(renderer, "_vaapi_works", lambda _: False)
    monkeypatch.setattr(renderer, "_cuda_scale_works", lambda _: works)
    caps = renderer.FFmpegRenderer().capabilities()
    assert caps.gpu_filters is works and caps.gpu_encode is works
    assert (caps.vcodec == "h264_nvenc") is works
    assert ("filters=cuda" in caps.fingerprint()) is works


def test_prefer_gpu_off():
    caps = renderer.FFmpegRenderer(prefer_gpu=False).capabilities()
    assert not caps.gpu_filters and not caps.gpu_encode
    assert caps.vcodec == "libx264"
    assert caps.encoder_backend == "cpu"


def test_qsv_selected_when_nvenc_is_unavailable(monkeypatch):
    monkeypatch.setattr(renderer, "_nvenc_works", lambda _: False)
    monkeypatch.setattr(renderer, "_qsv_works", lambda _: True)
    monkeypatch.setattr(renderer, "_amf_works", lambda _: False)
    monkeypatch.setattr(renderer, "_videotoolbox_works", lambda _: False)
    monkeypatch.setattr(renderer, "_vaapi_works", lambda _: False)
    monkeypatch.setattr(renderer, "_cuda_scale_works", lambda _: False)
    caps = renderer.FFmpegRenderer().capabilities()
    assert caps.gpu_encode
    assert caps.vcodec == "h264_qsv"
    assert caps.encoder_backend == "qsv"
    assert caps.available_encoders == ("h264_qsv",)


def test_encoder_args_and_hardware_upload_filters_are_explicit():
    assert renderer._encoder_args("h264_nvenc") == [
        "-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq"
    ]
    assert renderer._encoder_args("h264_qsv") == ["-c:v", "h264_qsv"]
    assert renderer._encoder_filter("h264_qsv") == (
        "format=nv12,hwupload=extra_hw_frames=64"
    )
    assert renderer._encoder_device_args("h264_vaapi") == [
        "-vaapi_device", renderer.VAAPI_DEVICE
    ]
    assert renderer._encoder_args("h264_amf") == ["-c:v", "h264_amf"]
    assert renderer._encoder_args("h264_videotoolbox") == [
        "-c:v", "h264_videotoolbox", "-q:v", "65"
    ]
    assert renderer._encoder_args("libx264") == [
        "-c:v", "libx264", "-preset", "fast", "-crf", "18"
    ]


def test_cuda_filters_only_on_opaque_track():
    tl = timeline([clip("a.mp4", 0, 1)], [clip("b.mp4", 0, 1)])
    graph = flatten_timeline(tl, FPS, 64, 36, gpu_scale=True).filter_complex
    assert graph.count("scale_cuda") == 1 and "hwdownload" in graph
    assert "scale_cuda" not in flatten_timeline(tl, FPS, 64, 36).filter_complex
