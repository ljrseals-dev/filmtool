import pytest
from filmtool.audio import AudioChain
def test_audio_filter_chain_roundtrip():
 c=AudioChain().simple_eq(freq=1000,gain=2).loudnorm()
 assert "equalizer" in c.compile_ffmpeg_af() and "loudnorm" in c.compile_ffmpeg_af()
 assert AudioChain.from_metadata(c.to_metadata()).compile_ffmpeg_af()==c.compile_ffmpeg_af()
@pytest.mark.skip(reason="BLOCKED: synchronized multi-track mix, automation, meters and full mix acceptance unverified")
def test_complete_audio_workflow(): pass
