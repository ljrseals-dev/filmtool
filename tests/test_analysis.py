"""M7 acceptance: scene cuts, honest stage results, caption re-timing."""
import shutil
import subprocess

import pytest

from filmtool.analysis import retime_captions, scene_detect, track_objects
from filmtool.stage import StageStatus

from .test_flattener import FPS, clip, timeline


def test_retime_drops_and_trims(tmp_path):
    src = tmp_path / "talk.wav"
    tl = timeline([clip(src, 1, 2), clip(src, 5, 2)])
    captions = [
        {"start": 0.0, "end": 0.5, "text": "cut away"},
        {"start": 2.5, "end": 3.5, "text": "trimmed"},
        {"start": 5.5, "end": 6.0, "text": "moved"},
    ]
    assert retime_captions(captions, tl, src) == [
        {"start": 1.5, "end": 2.0, "text": "trimmed"},
        {"start": 2.5, "end": 3.0, "text": "moved"},
    ]


def test_tracking_without_a_tracker_is_skipped():
    assert track_objects("x.mp4").status == StageStatus.SKIPPED


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_scene_detect_finds_the_cut(tmp_path):
    out = tmp_path / "two.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", f"color=c=red:s=64x36:r={FPS}:d=2",
         "-f", "lavfi", "-i", f"color=c=blue:s=64x36:r={FPS}:d=2",
         "-filter_complex", "[0][1]concat=n=2:v=1:a=0", str(out)], check=True)
    cuts = scene_detect(out, threshold=0.2)
    assert len(cuts) == 1 and abs(cuts[0] - 2.0) < 0.2
