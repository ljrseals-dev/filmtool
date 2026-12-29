"""M8 acceptance: capability honesty and the CUDA filter path."""
import shutil

import pytest

from filmtool import renderer
from filmtool.flattener import flatten_timeline

from .test_flattener import FPS, clip, timeline

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


@pytest.mark.parametrize("works", [True, False])
def test_capabilities_follow_the_probe(monkeypatch, works):
    monkeypatch.setattr(renderer, "_nvenc_works", lambda _: works)
    monkeypatch.setattr(renderer, "_cuda_scale_works", lambda _: works)
    caps = renderer.FFmpegRenderer().capabilities()
    assert caps.gpu_filters is works and caps.gpu_encode is works
    assert ("filters=cuda" in caps.fingerprint()) is works


def test_prefer_gpu_off():
    caps = renderer.FFmpegRenderer(prefer_gpu=False).capabilities()
    assert not caps.gpu_filters and not caps.gpu_encode


def test_cuda_filters_only_on_opaque_track():
    tl = timeline([clip("a.mp4", 0, 1)], [clip("b.mp4", 0, 1)])
    graph = flatten_timeline(tl, FPS, 64, 36, gpu_scale=True).filter_complex
    assert graph.count("scale_cuda") == 1 and "hwdownload" in graph
    assert "scale_cuda" not in flatten_timeline(tl, FPS, 64, 36).filter_complex
