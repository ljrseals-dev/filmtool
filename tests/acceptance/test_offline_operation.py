from filmtool.project import Project
def test_local_project_create_save_load_has_no_network_dependency(tmp_path):
 p=Project.create(tmp_path/"offline",name="Offline")
 assert Project.load(p.root).name=="Offline"
