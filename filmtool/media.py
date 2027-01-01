"""Local media ingestion, provenance, verification and relinking."""
from __future__ import annotations

import hashlib
import json
import math
import mimetypes
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .project import Project
from .stage import StageResult, StageStatus

DOCUMENT_EXTENSIONS = {".pdf", ".txt", ".md", ".markdown", ".fountain", ".fdx", ".srt", ".vtt", ".csv", ".json", ".xml", ".docx", ".odt"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp"}


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative_or_absolute(project: Project, path: Path) -> str:
    try:
        return str(path.resolve().relative_to(project.root))
    except ValueError:
        return str(path.resolve())


def _probe(path: Path) -> dict:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, check=True, timeout=30,
    )
    payload = json.loads(result.stdout)
    if not isinstance(payload, dict) or not isinstance(payload.get("streams", []), list):
        raise ValueError("ffprobe returned an invalid media metadata structure")
    return payload


def _duration_seconds(raw_duration: object) -> float | None:
    """Normalize ffprobe duration and reject values unsafe for timeline metadata."""
    if raw_duration is None or raw_duration == "" or raw_duration == "N/A":
        return None
    if isinstance(raw_duration, bool):
        raise ValueError(f"ffprobe returned an invalid duration: {raw_duration!r}")
    try:
        duration = float(raw_duration)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"ffprobe returned an invalid duration: {raw_duration!r}") from exc
    if not math.isfinite(duration) or duration < 0:
        raise ValueError(f"ffprobe returned an invalid duration: {raw_duration!r}")
    return duration


def _kind_for(path: Path, probe: dict | None) -> str:
    if path.suffix.lower() in DOCUMENT_EXTENSIONS:
        return "document"
    if probe is None:
        raise ValueError("media probe is required")
    kinds = {stream.get("codec_type") for stream in probe.get("streams", []) if isinstance(stream, dict)}
    if path.suffix.lower() in IMAGE_EXTENSIONS and "video" in kinds:
        return "image"
    if "video" in kinds:
        return "video"
    if "audio" in kinds:
        return "audio"
    raise ValueError("file contains no supported audio or video stream")


def _new_media_id(project: Project, path: Path) -> str:
    base = path.stem or "media"
    media_id, number = base, 2
    while media_id in project.media:
        media_id, number = f"{base}_{number}", number + 1
    return media_id


def ingest_media(project: Project, paths: Iterable[str | Path]) -> list[StageResult]:
    """Register local source files without moving, copying or modifying them."""
    results: list[StageResult] = []
    changed = False
    for raw_path in paths:
        path = Path(raw_path).expanduser().resolve()
        if not path.is_file():
            results.append(StageResult.failed("media-ingest", error=f"not a file: {path}"))
            continue
        try:
            stat = path.stat()
            checksum = sha256_file(path)
            probe = None if path.suffix.lower() in DOCUMENT_EXTENSIONS else _probe(path)
            kind = _kind_for(path, probe)
            duplicate = next((entry for entry in project.media.values()
                              if entry.metadata.get("sha256") == checksum), None)
            if duplicate is not None:
                results.append(StageResult(
                    stage="media-ingest", status=StageStatus.SKIPPED,
                    data=duplicate.id,
                    reason=f"duplicate content already registered as {duplicate.id}",
                    metadata={"kind": duplicate.kind, "sha256": checksum, "duplicate": True},
                ))
                continue
            streams = probe.get("streams", []) if probe else []
            video = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"), {})
            audio = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "audio"), {})
            fmt = probe.get("format", {}) if probe else {}
            if not isinstance(fmt, dict):
                raise ValueError("ffprobe returned invalid format metadata")
            duration = _duration_seconds(fmt.get("duration"))
            metadata = {
                "sha256": checksum,
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "mime_type": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                "imported_at": datetime.now(timezone.utc).isoformat(),
                "duration_seconds": duration,
                "width": video.get("width"),
                "height": video.get("height"),
                "video_codec": video.get("codec_name"),
                "audio_codec": audio.get("codec_name"),
                "sample_rate": audio.get("sample_rate"),
                "channels": audio.get("channels"),
                "container": fmt.get("format_name"),
            }
            media_id = _new_media_id(project, path)
            entry = project.register_media(media_id, path, kind=kind, **metadata)
            entry.duration_seconds = duration
            changed = True
            results.append(StageResult.procedural(
                "media-ingest", data=media_id, kind=kind, sha256=checksum, size_bytes=stat.st_size,
            ))
        except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError) as exc:
            results.append(StageResult.failed("media-ingest", error=f"{path}: {exc}"))
    if changed:
        project.save()
    return results


def list_media(project: Project, kind: str | None = None, query: str | None = None):
    entries = sorted(project.media.values(), key=lambda entry: entry.id.casefold())
    if kind:
        entries = [entry for entry in entries if entry.kind == kind]
    if query:
        needle = query.casefold()
        entries = [entry for entry in entries if needle in entry.id.casefold()
                   or needle in entry.path.casefold()
                   or needle in str(entry.metadata.get("mime_type", "")).casefold()]
    return entries


def find_missing_media(project: Project) -> list[str]:
    return [media_id for media_id, entry in project.media.items()
            if not project.resolve_path(entry.path).is_file()]


def verify_media(project: Project) -> list[dict]:
    results = []
    for media_id, entry in sorted(project.media.items()):
        path = project.resolve_path(entry.path)
        if not path.is_file():
            results.append({"id": media_id, "status": "missing", "path": str(path)})
            continue
        expected = entry.metadata.get("sha256")
        actual = sha256_file(path) if expected else None
        status = (
            "no_checksum_baseline" if expected is None
            else "checksum_match" if actual == expected
            else "checksum_mismatch"
        )
        results.append({
            "id": media_id,
            "status": status,
            "path": str(path),
            "expected_sha256": expected,
            "actual_sha256": actual,
            "integrity_note": "A matching checksum establishes byte identity only, not source authenticity or truth.",
        })
    return results


def relink_media(project: Project, media_id: str, new_path: str | Path, *, allow_checksum_mismatch: bool = False) -> None:
    if media_id not in project.media:
        raise KeyError(f"unknown media ID: {media_id}")
    path = Path(new_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    entry = project.media[media_id]
    actual = sha256_file(path)
    expected = entry.metadata.get("sha256")
    changed = expected is not None and actual != expected
    if changed and allow_checksum_mismatch is not True:
        raise PermissionError("relinked file checksum differs; explicit mismatch approval required")
    previous = entry.path
    entry.path = _relative_or_absolute(project, path)
    metadata = dict(entry.metadata)
    metadata.update({
        "relinked_from": previous,
        "relinked_at": datetime.now(timezone.utc).isoformat(),
        "sha256": actual,
        "size_bytes": path.stat().st_size,
    })
    if changed:
        metadata["previous_sha256"] = expected
        metadata["checksum_mismatch_approved"] = True
    entry.metadata = metadata
    if changed:
        entry.proxy_path = None
    project.save()


def generate_thumbnail(project: Project, media_id: str, *, overwrite: bool = False) -> StageResult:
    if media_id not in project.media:
        return StageResult.failed("thumbnail", error=f"unknown media ID: {media_id}")
    entry = project.media[media_id]
    if entry.kind not in ("video", "image"):
        return StageResult.skipped("thumbnail", reason="thumbnail requires video or image media")
    source = project.resolve_path(entry.path)
    if not source.is_file():
        return StageResult.failed("thumbnail", error=f"source missing: {source}")
    thumbnail_dir = project.root / ".filmtool" / "thumbnails"
    thumbnail_dir.mkdir(parents=True, exist_ok=True)
    destination = thumbnail_dir / f"{media_id}.jpg"
    if destination.exists() and not overwrite:
        return StageResult.skipped("thumbnail", reason="thumbnail already exists")
    fd, temporary_name = tempfile.mkstemp(suffix=".jpg", dir=str(thumbnail_dir))
    os.close(fd)
    temporary = Path(temporary_name)
    command = ["ffmpeg", "-hide_banner", "-v", "error", "-y"]
    if entry.kind == "video":
        command.extend(["-ss", "0.5"])
    command.extend([
        "-i", str(source), "-frames:v", "1",
        "-vf", "scale=320:-2:force_original_aspect_ratio=decrease",
        "-q:v", "4", str(temporary),
    ])
    try:
        subprocess.run(command, capture_output=True, text=True, check=True, timeout=30)
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise RuntimeError("thumbnail output is empty")
        os.replace(temporary, destination)
        metadata = dict(entry.metadata)
        metadata["thumbnail_path"] = str(destination.relative_to(project.root))
        entry.metadata = metadata
        project.save()
        return StageResult.procedural("thumbnail", data=destination, media_id=media_id)
    except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        return StageResult.failed("thumbnail", error=str(exc))
