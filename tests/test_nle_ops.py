import pytest
otio = pytest.importorskip("opentimelineio")

from filmtool import nle_core as core
from filmtool.nle_ops import edit_track


def _range(start, dur):
    return otio.opentime.TimeRange(otio.opentime.RationalTime(start, 24),
                                   otio.opentime.RationalTime(dur, 24))


class FakeProject:
    fps = 24

    def __init__(self):
        track = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
        for name in "ab":
            track.append(otio.schema.Clip(
                name=name, source_range=_range(10, 20),
                media_reference=otio.schema.ExternalReference(
                    target_url=f"{name}.mp4", available_range=_range(0, 100))))
        self.timeline = otio.schema.Timeline(tracks=[track])
        self.fail = False

    def save(self):
        if self.fail:
            raise OSError("disk full")


def durations(project):
    return [c.source_range.duration.value for c in project.timeline.tracks[0]]


def test_roll_applies():
    project = FakeProject()
    edit_track(project, 0, core.roll, 0, 5)
    assert durations(project) == [25, 15]


def test_failed_save_rolls_back():
    project = FakeProject()
    edit_track(project, 0, core.slip, 0, 0)
    project.fail = True
    with pytest.raises(OSError):
        edit_track(project, 0, core.roll, 0, 5)
    assert durations(project) == [20, 20]
