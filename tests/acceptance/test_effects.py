import opentimelineio as otio,pytest
from filmtool.effects import set_effects,effect_expression
from filmtool.keyframes import Keyframe,KeyframeTrack
def test_effect_parameters_and_frame_expression():
 c=otio.schema.Clip();set_effects(c,opacity=KeyframeTrack([Keyframe(0,0),Keyframe(1,1)]),brightness=.1)
 assert c.metadata["filmtool"]["effects"]["brightness"]==.1
 assert effect_expression(c,"opacity")
@pytest.mark.skip(reason="BLOCKED: complete named VFX catalogue not implemented/verified")
def test_full_effect_catalogue(): pass
