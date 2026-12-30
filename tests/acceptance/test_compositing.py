import opentimelineio as otio
from .conftest import clip,timeline,FPS
from .support.media import pixel
def test_two_track_composite_pixels(tmp_path,red,blue,renderer):
 out=tmp_path/"mix.mp4"; r=renderer.render_part(timeline([clip(red)],[clip(blue)]),out,0,20,FPS,64,36)
 assert r.ok,r.error
 px=pixel(out,.5); assert px[2]>px[0]
