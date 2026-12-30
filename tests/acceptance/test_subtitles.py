from filmtool.subtitles import parse_srt,parse_vtt,export_srt,export_vtt,save_subtitle_track,load_subtitle_track
def test_srt_vtt_roundtrip_and_persistence(project):
 t=parse_srt("1\n00:00:01,000 --> 00:00:02,000\nHello\n","en")
 assert "Hello" in export_srt(t) and "WEBVTT" in export_vtt(t)
 save_subtitle_track(project,t); assert load_subtitle_track(project,t.id).cues[0].start_ms==1000
def test_vtt_parse():
 assert parse_vtt("WEBVTT\n\n00:00:00.500 --> 00:00:01.500\nHi\n").cues[0].start_ms==500
