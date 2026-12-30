import opentimelineio as otio,pytest
from filmtool.effects import set_effects
def test_basic_grade_parameters_persist():
 c=otio.schema.Clip();set_effects(c,brightness=.1,contrast=1.2,saturation=1.1)
 assert c.metadata["filmtool"]["effects"]=={"brightness":.1,"contrast":1.2,"saturation":1.1}
@pytest.mark.skip(reason="BLOCKED: scopes, LUT pipeline, lift/gamma/gain and color-space conformance unverified")
def test_advanced_color_science(): pass
