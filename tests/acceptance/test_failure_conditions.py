import pytest
from filmtool.project import Project


def test_missing_project_fails_closed(tmp_path):
    with pytest.raises(FileNotFoundError):
        Project.load(tmp_path / "missing")


def test_invalid_effect_parameter_rejected():
    import opentimelineio as otio
    from filmtool.effects import set_effects

    with pytest.raises(ValueError):
        set_effects(otio.schema.Clip(), opacity=2)


def test_corrupt_otio_recovers_last_committed_snapshot(project):
    # Project.save writes a checksummed snapshot before replacing canonical files.
    original = (project.root / "timeline.otio").read_bytes()
    (project.root / "timeline.otio").write_text("{broken", encoding="utf-8")

    loaded = Project.load(project.root)

    assert loaded.recovery_performed is True
    assert (project.root / "timeline.otio").read_bytes() == original
    assert loaded.timeline is not None
