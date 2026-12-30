from filmtool_ui.workspaces import ProductionWorkspace, MediaPanel, ScriptPanel, StoryboardPanel, SubtitlePanel


def test_workspace_classes_are_importable_without_display():
    assert ProductionWorkspace is not None
    assert MediaPanel is not None
    assert ScriptPanel is not None
    assert StoryboardPanel is not None
    assert SubtitlePanel is not None
