"""OTIO canonical timeline model, script-driven timing, robust duration."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

import opentimelineio as otio


@dataclass
class ScriptLine:
    id: str
    speaker: str
    text: str
    measured_duration: float | None = None
    marks: list[float] = field(default_factory=list)


def build_timeline_from_script(
    lines: list[ScriptLine],
    fps: float,
    pauses: dict[str, float] | None = None,
) -> otio.schema.Timeline:
    """Build a Timeline where each line becomes a clip (or placeholder gap)."""
    tl = otio.schema.Timeline(name="script-driven")
    track = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)

    for line in lines:
        dur = line.measured_duration or 0.0
        if dur <= 0:
            gap = otio.schema.Gap(duration=otio.opentime.RationalTime(1, fps))
            gap.metadata["filmtool"] = {"line_id": line.id, "pending_measure": True}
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
            "marks_seconds": list(line.marks),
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
    """Stable hash of editorial data for resumable render keys."""
    payload = otio.adapters.write_to_string(tl, "otio_json")
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def timeline_duration_seconds(tl: otio.schema.Timeline) -> float:
    """Robust duration: try Timeline.duration(), fall back to summing children."""
    try:
        d = tl.duration()
        if d is not None:
            secs = d.to_seconds()
            if secs > 0:
                return secs
    except Exception:
        pass

    total = 0.0
    for track in tl.tracks:
        for child in track:
            try:
                dur = child.duration()
                if dur is not None:
                    total += dur.to_seconds()
            except Exception:
                continue
    return total
