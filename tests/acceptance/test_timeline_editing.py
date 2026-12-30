import pytest
from filmtool.project import Project
def test_real_add_clip_and_persistence(project,red):
 r=project.add_clip(red); assert r.ok,r.error
 assert project.status()["clips"]==1
 assert Project.load(project.root).status()["clips"]==1
@pytest.mark.skip(reason="BLOCKED: roll/slip/slide/rate-stretch/insert/overwrite/J-L cuts/grouping APIs not established")
def test_advanced_editing_operations(): pass
