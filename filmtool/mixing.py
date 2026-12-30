"""Clip, track and master audio chains stored in OTIO metadata.

clip.metadata["filmtool"]["audio_chain"], track.metadata[...]["audio_chain"]
and timeline.metadata["filmtool"]["master_chain"] hold AudioChain metadata.
Master normalization is opt-in through timeline.metadata["filmtool"]["master_chain"].

Timeline files can come from other people, so only listed filters and plain
parameter values are accepted.
"""
from __future__ import annotations

import re

from .audio import AudioChain, FilterNode

ALLOWED = {
    "volume", "equalizer", "highpass", "lowpass", "acompressor", "alimiter",
    "loudnorm", "afade",
}
_SAFE = re.compile(r"[A-Za-z0-9._+\- ]+")


def set_chain(obj, chain: AudioChain, key: str = "audio_chain") -> None:
    """Store a chain on a clip or track (key="master_chain" for a timeline)."""
    metadata = obj.metadata.get("filmtool")
    metadata = dict(metadata.items()) if metadata is not None and hasattr(metadata, "items") else {}
    metadata[key] = chain.to_metadata()
    obj.metadata["filmtool"] = metadata


def get_chain(obj, key: str = "audio_chain") -> AudioChain | None:
    data = (obj.metadata.get("filmtool") or {}).get(key)
    if data is None:
        return None
    nodes = []
    for d in data:
        name = str(d["name"])
        params = {str(k): str(v) for k, v in dict(d.get("params") or {}).items()}
        if name not in ALLOWED:
            raise ValueError(f"audio filter not allowed: {name!r}")
        for k, v in params.items():
            if not (_SAFE.fullmatch(k) and _SAFE.fullmatch(v)):
                raise ValueError(f"unsafe audio parameter: {k!r}={v!r}")
        nodes.append(FilterNode(name, params))
    return AudioChain(nodes)


def chain_suffix(obj) -> str:
    """",filters" to append to a filter line, or "" when there is no chain."""
    chain = get_chain(obj)
    text = chain.compile_ffmpeg_af() if chain else ""
    return f",{text}" if text else ""


def master_filters(timeline) -> str:
    chain = get_chain(timeline, "master_chain")
    # Automatic loudnorm is deliberately not inserted: silent tracks are valid
    # timeline content, and FFmpeg loudnorm can emit NaN samples for silence.
    # Normalization is opt-in through an explicit master_chain.
    text = chain.compile_ffmpeg_af() if chain is not None else ""
    # loudnorm upsamples internally, so always return to 48 kHz.
    return (f"{text}," if text else "") + "aresample=48000"
