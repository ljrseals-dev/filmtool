import pytest

from filmtool.project import Project
from filmtool.subtitles import (
    export_srt, export_vtt, export_subtitle_file, import_subtitle_file, load_subtitle_track,
    parse_srt, parse_vtt, retime_subtitles, save_subtitle_track,
)


def test_srt_round_trip_unicode():
    source = "1\n00:00:01,000 --> 00:00:02,500\nHola, 世界!\n"
    track = parse_srt(source, language="es")
    assert track.language == "es"
    assert track.cues[0].text == "Hola, 世界!"
    assert "00:00:01,000 --> 00:00:02,500" in export_srt(track)


def test_vtt_parses_header_and_cue_settings():
    source = "WEBVTT\n\nintro\n00:01.000 --> 00:02.250 align:start\nBonjour.\n"
    track = parse_vtt(source, language="fr")
    assert track.cues[0].start_ms == 1000
    assert track.cues[0].end_ms == 2250
    assert export_vtt(track).startswith("WEBVTT\n")


def test_subtitle_track_persists_and_imports(tmp_path):
    project = Project.create(tmp_path / "project")
    file = tmp_path / "captions.srt"
    file.write_text("1\n00:00:00,000 --> 00:00:01,000\n字幕\n", encoding="utf-8")
    track = import_subtitle_file(project, file, language="zh-Hans")
    loaded = load_subtitle_track(project, track.id)
    assert loaded.language == "zh-Hans"
    assert loaded.cues[0].text == "字幕"
    assert save_subtitle_track(project, loaded).is_file()


def test_retime_quantizes_to_frame_boundaries_and_rejects_negative():
    track = parse_srt("1\n00:00:00,100 --> 00:00:01,100\nText\n")
    shifted = retime_subtitles(track, offset_ms=100, fps=25)
    assert shifted.cues[0].start_ms == 200
    assert shifted.cues[0].end_ms == 1200
    with pytest.raises(ValueError):
        retime_subtitles(track, offset_ms=-200)


def test_invalid_ranges_and_unsafe_track_ids_are_rejected(tmp_path):
    project = Project.create(tmp_path / "project")
    track = parse_srt("1\n00:00:00,000 --> 00:00:01,000\nText\n")
    track.id = "../outside"
    with pytest.raises(ValueError, match="unsafe"):
        save_subtitle_track(project, track)
    with pytest.raises(ValueError):
        parse_srt("1\n00:00:02,000 --> 00:00:01,000\nInvalid\n")



def test_export_does_not_overwrite_without_explicit_approval(tmp_path):
    track = parse_srt("1\n00:00:00,000 --> 00:00:01,000\nText\n")
    destination = tmp_path / "captions.srt"
    destination.write_text("existing", encoding="utf-8")
    with pytest.raises(FileExistsError):
        export_subtitle_file(track, destination)
    export_subtitle_file(track, destination, overwrite=True)
    assert "Text" in destination.read_text(encoding="utf-8")
