from filmtool.timeline import (
    ScriptLine,
    build_timeline_from_script,
    timeline_duration_seconds,
    timeline_hash,
)


def test_build_and_hash():
    lines = [
        ScriptLine("l1", "A", "hi", measured_duration=2.0),
        ScriptLine("l2", "B", "there", measured_duration=3.0),
    ]
    tl = build_timeline_from_script(lines, fps=30)
    h = timeline_hash(tl)
    assert len(h) == 16
    # Rebuild → identical hash
    tl2 = build_timeline_from_script(lines, fps=30)
    assert timeline_hash(tl2) == h


def test_duration_sum():
    tl = build_timeline_from_script(
        [
            ScriptLine("l1", "A", "hi", measured_duration=2.0),
            ScriptLine("l2", "B", "there", measured_duration=3.0),
        ],
        fps=30,
        pauses={"l1": 0.5},
    )
    assert timeline_duration_seconds(tl) == 5.5


def test_pending_measure_gap():
    tl = build_timeline_from_script(
        [ScriptLine("l1", "A", "unmeasured")], fps=30
    )
    # One gap placeholder, ~1 frame
    assert timeline_duration_seconds(tl) > 0.0
