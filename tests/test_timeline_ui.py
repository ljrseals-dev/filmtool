from filmtool_ui.timeline import format_timecode


def test_timecode_uses_project_frame_rate():
    assert format_timecode(3661.5, 24) == "01:01:01:12"


def test_timecode_rejects_invalid_frame_rate():
    import pytest
    with pytest.raises(ValueError):
        format_timecode(1, 0)
