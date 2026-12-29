from filmtool.audio import AudioChain, FilterNode


def test_compile_simple():
    chain = AudioChain().add(FilterNode("loudnorm", {"I": "-16"}))
    assert chain.compile_ffmpeg_af() == "loudnorm=I=-16"


def test_escape_comma_and_colon():
    chain = AudioChain().add(FilterNode("compand", {
        "attacks": "0.3,0.8",
        "decays": "0.5:1.0",
    }))
    compiled = chain.compile_ffmpeg_af()
    assert "attacks=0.3\\,0.8" in compiled
    assert "decays=0.5\\:1.0" in compiled


def test_roundtrip_metadata():
    original = AudioChain().loudnorm().simple_eq(freq=200, gain=-3.0)
    restored = AudioChain.from_metadata(original.to_metadata())
    assert restored.compile_ffmpeg_af() == original.compile_ffmpeg_af()


def test_empty_chain():
    assert AudioChain().compile_ffmpeg_af() == ""
