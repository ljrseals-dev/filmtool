from filmtool.keyframes import Keyframe,KeyframeTrack,cubic_bezier
import pytest
def test_keyframes_start_middle_end_and_bezier():
 t=KeyframeTrack([Keyframe(0,0),Keyframe(1,10)])
 assert t.value_at(0)==0 and t.value_at(.5)==pytest.approx(5) and t.value_at(1)==10
 assert cubic_bezier(.5,(.33,.33),(.67,.67))==pytest.approx(.5,abs=.02)
