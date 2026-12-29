"""
OTIO-centric timeline model.

The timeline is the single source of truth.  No rendering backend owns
editorial state.  An optional script-to-timeline pipeline turns measured
voice durations into frame-accurate clip start/end times so that
re-recording a line shifts everything downstream automatically.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

import opentimelineio as otio


@dataclass
class ScriptLine:
    """One spoken line that may become a clip on the timeline."""

    id: str
    speaker: str
    text: str
    measured_duration: float | None = None  # seconds, filled by voice stage
    marks: list[float] = field(default_factory=list)  # sentence start offsets


def build_timeline_from_script(
    lines: list[ScriptLine],
    fps: float,
    pauses: dict[str, float] | None = None,
) -> otio.schema.Timeline:
    """
    Build an OTIO Timeline from a list of script lines.

    The script is the single source of truth.  No fixed absolute times
    are baked in; durations come from measured audio (or remain gaps
    until measurement occurs).
    """
    tl = otio.schema.Timeline(name="script-driven")
    track = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)

    for line in lines:
        dur = line.measured_duration or 0.0
        if dur <= 0:
            # No measured audio yet → represent as a gap with metadata.
            gap = otio.schema.Gap(
                duration=otio.opentime.RationalTime(1, fps)
            )
            gap.metadata["filmtool"] = {
                "line_id": line.id,
                "pending_measure": True,
                "speaker": line.speaker,
                "text": line.text,
            }
            track.append(gap)
            continue

        clip = otio.schema.Clip(
            name=line.id,
            media_reference=otio.schema.ExternalReference(
                target_url=f"audio/{line.id}.wav"
            ),
            source_range=otio.opentime.TimeRange(
                start_time=otio.opentime.RationalTime(0, fps),
                duration=otio.opentime.RationalTime(round(dur * fps), fps),
            ),
        )
        clip.metadata["filmtool"] = {
            "speaker": line.speaker,
            "text": line.text,
            "marks_seconds": line.marks,
        }
        track.append(clip)

        pause = (pauses or {}).get(line.id, 0.0)
        if pause > 0:
            gap = otio.schema.Gap(
                duration=otio.opentime.RationalTime(round(pause * fps), fps)
            )
            track.append(gap)

    tl.tracks.append(track)
    return tl


def timeline_hash(tl: otio.schema.Timeline) -> str:
    """
    Stable content hash of editorial data for resumable-render keys.

    Uses the OTIO JSON serialisation so that any change to clips,
    transitions, or metadata produces a different hash.
    """
    payload = otio.adapters.write_to_string(tl, "otio_json")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def attach_audio_chain(
    item: otio.core.Composable,
    chain_metadata: list[dict[str, Any]],
) -> None:
    """Store an AudioChain serialisation inside OTIO item metadata."""
    meta = item.metadata.setdefault("filmtool", {})
    meta["audio_chain"] = chain_metadata


def get_audio_chain_metadata(
    item: otio.core.Composable,
) -> list[dict[str, Any]] | None:
    """Retrieve a previously stored AudioChain serialisation."""
    meta = item.metadata.get("filmtool", {})
    return meta.get("audio_chain")


def attach_keyframe_track(
    item: otio.core.Composable,
    property_name: str,
    track_data: list[dict],
) -> None:
    """Store a KeyframeTrack serialisation for a named property."""
    meta = item.metadata.setdefault("filmtool", {})
    kfs = meta.setdefault("keyframes", {})
    kfs[property_name] = track_data


def get_keyframe_track_data(
    item: otio.core.Composable,
    property_name: str,
) -> list[dict] | None:
    """Retrieve a KeyframeTrack serialisation for a named property."""
    meta = item.metadata.get("filmtool", {})
    kfs = meta.get("keyframes", {})
    return kfs.get(property_name)
