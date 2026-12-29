from pathlib import Path
from filmtool.renderer import RenderCapabilities
from filmtool.render_manager import RenderManager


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
