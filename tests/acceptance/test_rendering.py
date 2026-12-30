import opentimelineio as otio
from .conftest import clip,timeline,FPS
from .support.media import probe,pixel
def test_real_cpu_export_probe_and_pixels(tmp_path,red,renderer):
 out=tmp_path/"export.mp4";r=renderer.render_part(timeline([clip(red)]),out,0,20,FPS,64,36)
 assert r.ok,r.error
 assert any(s.get("codec_type")=="video" for s in probe(out)["streams"])
 assert pixel(out,.5)[0]>180
def test_gpu_capability_report_is_honest(renderer):
 c=renderer.capabilities();assert c.backend=="ffmpeg" and not c.gpu_encode and not c.gpu_filters
