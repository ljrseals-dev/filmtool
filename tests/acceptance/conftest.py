import shutil,subprocess
from pathlib import Path
import pytest,opentimelineio as otio
from filmtool.project import Project
from filmtool.renderer import FFmpegRenderer
FPS=10
def require_ffmpeg():
 if not shutil.which("ffmpeg") or not shutil.which("ffprobe"): pytest.skip("BLOCKED: FFmpeg/FFprobe unavailable")
def make_video(path,color,duration=2):
 require_ffmpeg(); path=Path(path)
 subprocess.run(["ffmpeg","-y","-v","error","-f","lavfi","-i",f"color=c={color}:s=64x36:r=10:d={duration}","-an","-c:v","libx264","-pix_fmt","yuv420p",str(path)],check=True)
 return path
def clip(path):
 return otio.schema.Clip(media_reference=otio.schema.ExternalReference(target_url=str(path)),source_range=otio.opentime.TimeRange(otio.opentime.RationalTime(0,FPS),otio.opentime.RationalTime(20,FPS)))
def timeline(*layers):
 t=otio.schema.Timeline(name="acceptance")
 for i,items in enumerate(layers):
  tr=otio.schema.Track(name=f"V{i+1}",kind=otio.schema.TrackKind.Video)
  for item in items: tr.append(item)
  t.tracks.append(tr)
 return t
@pytest.fixture
def project(tmp_path): return Project.create(tmp_path/"film",name="Acceptance",fps=FPS,width=64,height=36)
@pytest.fixture
def red(tmp_path): return make_video(tmp_path/"red.mp4","red")
@pytest.fixture
def blue(tmp_path): return make_video(tmp_path/"blue.mp4","blue")
@pytest.fixture
def renderer(): require_ffmpeg(); return FFmpegRenderer(prefer_gpu=False)
