import pytest
from filmtool.project import Project
def test_missing_project_fails_closed(tmp_path):
 with pytest.raises(FileNotFoundError):Project.load(tmp_path/"missing")
def test_invalid_effect_parameter_rejected():
 import opentimelineio as otio
 from filmtool.effects import set_effects
 with pytest.raises(ValueError):set_effects(otio.schema.Clip(),opacity=2)
def test_corrupt_otio_rejected(project):
 (project.root/"timeline.otio").write_text("{broken")
 with pytest.raises(Exception):Project.load(project.root)
