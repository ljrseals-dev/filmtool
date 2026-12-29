"""M5 acceptance: round-trip of clips and markers."""
import opentimelineio as otio
import pytest

from filmtool.interchange import export_edl, export_fcpxml, import_fcpxml


def small_timeline():
    def t(frames):
        return otio.opentime.RationalTime(frames, 24)

    def span(start, dur):
        return otio.opentime.TimeRange(start_time=t(start), duration=t(dur))

    tl = otio.schema.Timeline(name="rt")
    track = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
    for name in ("a", "b"):
        track.append(otio.schema.Clip(
            name=name,
            media_reference=otio.schema.ExternalReference(
                target_url=f"file:///tmp/{name}.mov", available_range=span(0, 240)),
            source_range=span(0, 48),
        ))
    track[0].markers.append(
        otio.schema.Marker(name="note", marked_range=span(12, 1)))
    tl.tracks.append(track)
    return tl


def clips(tl):
    return [i for tr in tl.tracks for i in tr if isinstance(i, otio.schema.Clip)]


def test_fcpxml_round_trip(tmp_path):
    pytest.importorskip("otio_fcpx_xml_adapter")
    xml, back = tmp_path / "a.fcpxml", tmp_path / "back.otio"
    result = export_fcpxml(small_timeline(), xml)
    assert result.ok, result.error
    result = import_fcpxml(xml, back)
    assert result.ok, result.error
    loaded = clips(otio.adapters.read_from_file(str(back)))
    assert [c.duration().to_seconds() for c in loaded] == [2.0, 2.0]
    assert [m.name for c in loaded for m in c.markers] == ["note"]


def test_edl_export(tmp_path):
    pytest.importorskip("otio_cmx3600_adapter")
    out = tmp_path / "a.edl"
    result = export_edl(small_timeline(), out)
    assert result.ok, result.error
    loaded = otio.adapters.read_from_file(str(out), "cmx_3600", rate=24)
    assert [c.duration().to_seconds() for c in clips(loaded)] == [2.0, 2.0]
