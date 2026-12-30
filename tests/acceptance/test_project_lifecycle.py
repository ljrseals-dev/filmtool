from filmtool.project import Project
from .support.integrity import verify
def test_create_save_close_reopen(project):
 project.save(); old=project.status(); loaded=Project.load(project.root)
 assert loaded.name==old["name"] and loaded.fps==10
 assert loaded.width==64 and loaded.height==36 and loaded.timeline is not None
 verify(project.root)
