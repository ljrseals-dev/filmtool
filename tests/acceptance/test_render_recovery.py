from filmtool.project import Project
def test_interrupted_save_recovers_last_committed_snapshot(project):
 old=(project.root/"project.json").read_bytes();project.name="Committed";project.save()
 (project.root/"project.json").write_bytes(old)
 loaded=Project.load(project.root)
 assert loaded.name=="Committed" and loaded.recovery_performed
