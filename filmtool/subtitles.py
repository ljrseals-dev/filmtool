"""Unicode-safe SRT/WebVTT subtitle editing and project persistence."""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .project import Project


TIME_RE = re.compile(r"^(?:(\d{2}):)?(\d{2}):(\d{2})[,.](\d{3})$")


@dataclass
class SubtitleCue:
    id: str
    start_ms: int
    end_ms: int
    text: str


@dataclass
class SubtitleTrack:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    language: str = "und"
    cues: list[SubtitleCue] = field(default_factory=list)
    source_format: str = "srt"


def _parse_time(value: str) -> int:
    match = TIME_RE.match(value.strip())
    if not match:
        raise ValueError(f"invalid subtitle timestamp: {value!r}")
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    seconds = int(match.group(3))
    millis = int(match.group(4))
    if minutes >= 60 or seconds >= 60:
        raise ValueError(f"invalid subtitle timestamp: {value!r}")
    return ((hours * 3600 + minutes * 60 + seconds) * 1000) + millis


def _format_time(milliseconds: int, separator: str) -> str:
    if type(milliseconds) is not int or milliseconds < 0:
        raise ValueError("subtitle time must be a non-negative integer millisecond value")
    total_seconds, millis = divmod(milliseconds, 1000)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{separator}{millis:03d}"


def validate_subtitle_track(track: SubtitleTrack) -> list[str]:
    errors = []
    if not track.language or not isinstance(track.language, str):
        errors.append("subtitle language must be a non-empty tag")
    ids = [cue.id for cue in track.cues]
    if len(ids) != len(set(ids)):
        errors.append("subtitle cue IDs must be unique")
    previous_start = -1
    for cue in track.cues:
        if type(cue.start_ms) is not int or type(cue.end_ms) is not int:
            errors.append(f"cue {cue.id} times must be integer milliseconds")
            continue
        if cue.start_ms < 0 or cue.end_ms <= cue.start_ms:
            errors.append(f"cue {cue.id} has an invalid time range")
        if cue.start_ms < previous_start:
            errors.append("subtitle cues must be sorted by start time")
        previous_start = cue.start_ms
        if not isinstance(cue.text, str):
            errors.append(f"cue {cue.id} text must be a string")
    return errors


def _parse_subtitle_text(text: str, language: str, source_format: str) -> SubtitleTrack:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    blocks = re.split(r"\n\s*\n", normalized.strip())
    track = SubtitleTrack(language=language, source_format=source_format)
    for block in blocks:
        lines = [line.rstrip() for line in block.split("\n")]
        lines = [line for line in lines if line.strip()]
        if not lines:
            continue
        if source_format == "vtt" and lines[0].strip().upper().startswith("WEBVTT"):
            continue
        if lines[0].startswith(("NOTE", "STYLE", "REGION")):
            continue
        timing_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing_index is None:
            if source_format == "vtt" and len(lines) == 1 and lines[0].startswith("WEBVTT"):
                continue
            raise ValueError(f"subtitle block has no timing line: {block[:80]!r}")
        timing = lines[timing_index]
        start_text, end_text = timing.split("-->", 1)
        end_text = end_text.strip().split()[0]
        start_ms, end_ms = _parse_time(start_text), _parse_time(end_text)
        cue_text = "\n".join(lines[timing_index + 1:]).strip()
        track.cues.append(SubtitleCue(
            id=str(uuid.uuid4()), start_ms=start_ms, end_ms=end_ms, text=cue_text,
        ))
    track.cues.sort(key=lambda cue: (cue.start_ms, cue.end_ms))
    errors = validate_subtitle_track(track)
    if errors:
        raise ValueError("invalid subtitle track: " + "; ".join(errors))
    return track


def parse_srt(text: str, language: str = "und") -> SubtitleTrack:
    return _parse_subtitle_text(text, language, "srt")


def parse_vtt(text: str, language: str = "und") -> SubtitleTrack:
    return _parse_subtitle_text(text, language, "vtt")


def export_srt(track: SubtitleTrack) -> str:
    errors = validate_subtitle_track(track)
    if errors:
        raise ValueError("invalid subtitle track: " + "; ".join(errors))
    blocks = []
    for index, cue in enumerate(track.cues, 1):
        blocks.append(
            f"{index}\n{_format_time(cue.start_ms, ',')} --> "
            f"{_format_time(cue.end_ms, ',')}\n{cue.text}"
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def export_vtt(track: SubtitleTrack) -> str:
    errors = validate_subtitle_track(track)
    if errors:
        raise ValueError("invalid subtitle track: " + "; ".join(errors))
    blocks = ["WEBVTT", ""]
    for cue in track.cues:
        blocks.extend([
            f"{_format_time(cue.start_ms, '.')} --> {_format_time(cue.end_ms, '.')}",
            cue.text,
            "",
        ])
    return "\n".join(blocks).rstrip() + "\n"


def retime_subtitles(track: SubtitleTrack, offset_ms: int = 0, fps: float | None = None) -> SubtitleTrack:
    if type(offset_ms) is not int:
        raise ValueError("offset_ms must be an integer")
    if fps is not None and (not isinstance(fps, (int, float)) or fps <= 0):
        raise ValueError("fps must be positive")
    updated = SubtitleTrack(
        id=track.id, language=track.language, source_format=track.source_format,
        cues=[],
    )
    for cue in track.cues:
        start = cue.start_ms + offset_ms
        end = cue.end_ms + offset_ms
        if fps is not None:
            start = round(start * fps / 1000) * 1000
            end = round(end * fps / 1000) * 1000
            start = round(start / fps)
            end = round(end / fps)
        updated.cues.append(SubtitleCue(cue.id, start, end, cue.text))
    errors = validate_subtitle_track(updated)
    if errors:
        raise ValueError("retimed subtitles are invalid: " + "; ".join(errors))
    return updated


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    except Exception:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


def save_subtitle_track(project: Project, track: SubtitleTrack) -> Path:
    errors = validate_subtitle_track(track)
    if errors:
        raise ValueError("invalid subtitle track: " + "; ".join(errors))
    if not isinstance(track.id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", track.id):
        raise ValueError("subtitle track ID contains unsafe path characters")
    metadata_dir = project.root / ".filmtool"
    subtitle_dir = metadata_dir / "subtitles"
    if metadata_dir.is_symlink() or subtitle_dir.is_symlink():
        raise ValueError("subtitle storage directories must not be symlinks")
    path = subtitle_dir / f"{track.id}.json"
    payload = {"schema_version": 1, "track": asdict(track)}
    _atomic_write(path, json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
    return path


def load_subtitle_track(project: Project, track_id: str) -> SubtitleTrack:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", track_id):
        raise ValueError("subtitle track ID contains unsafe path characters")
    metadata_dir = project.root / ".filmtool"
    subtitle_dir = metadata_dir / "subtitles"
    path = subtitle_dir / f"{track_id}.json"
    if metadata_dir.is_symlink() or subtitle_dir.is_symlink() or path.is_symlink():
        raise ValueError("subtitle storage paths must not be symlinks")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ValueError("unsupported subtitle track schema")
    raw = payload.get("track", {})
    track = SubtitleTrack(
        id=raw.get("id", track_id),
        language=raw.get("language", "und"),
        source_format=raw.get("source_format", "srt"),
        cues=[SubtitleCue(**cue) for cue in raw.get("cues", [])],
    )
    errors = validate_subtitle_track(track)
    if errors:
        raise ValueError("stored subtitle track is invalid: " + "; ".join(errors))
    return track


def import_subtitle_file(project: Project, path: str | Path, language: str = "und") -> SubtitleTrack:
    source = Path(path)
    text = source.read_text(encoding="utf-8-sig")
    suffix = source.suffix.lower()
    if suffix == ".srt":
        track = parse_srt(text, language)
    elif suffix == ".vtt":
        track = parse_vtt(text, language)
    else:
        raise ValueError("subtitle import supports .srt and .vtt files")
    save_subtitle_track(project, track)
    return track


def export_subtitle_file(track: SubtitleTrack, path: str | Path, *, overwrite: bool = False) -> Path:
    destination = Path(path)
    suffix = destination.suffix.lower()
    content = export_srt(track) if suffix == ".srt" else export_vtt(track) if suffix == ".vtt" else None
    if content is None:
        raise ValueError("subtitle export supports .srt and .vtt files")
    if destination.exists() and overwrite is not True:
        raise FileExistsError(f"subtitle export already exists: {destination}")
    _atomic_write(destination, content.encode("utf-8"))
    return destination
