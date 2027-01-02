"""Project model: timeline + media root + proxy map + persistence."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

import opentimelineio as otio

from .paths import media_path
from .proxy import generate_proxy
from .stage import StageResult
from .timeline import timeline_hash, timeline_duration_seconds


def _atomic_write(path: Path, content: bytes) -> None:
    """Write one file with fsync + atomic replacement in the same directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
        try:
            directory_fd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            pass
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _recover_project_save(root: Path) -> tuple[dict[str, Any] | None, bool]:
    """Restore the last committed snapshot if the two-file replace was interrupted."""
    metadata_dir = root / ".filmtool"
    snapshots_root = metadata_dir / "snapshots"
    if metadata_dir.is_symlink() or snapshots_root.is_symlink():
        raise RuntimeError("project recovery directories must not be symlinks")
    state_path = metadata_dir / "save_state.json"
    if not state_path.exists():
        return None, False
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"project save manifest is unreadable: {exc}") from exc
    if not isinstance(state, dict) or state.get("schema_version") != 1:
        raise RuntimeError("unsupported or malformed project save manifest")
    relative_snapshot = state.get("snapshot_dir")
    if not isinstance(relative_snapshot, str) or not relative_snapshot:
        raise RuntimeError("project save manifest has no snapshot directory")
    snapshot_dir = (root / relative_snapshot).resolve()
    resolved_snapshots_root = snapshots_root.resolve()
    if not snapshot_dir.is_relative_to(resolved_snapshots_root):
        raise RuntimeError("project save snapshot escapes the snapshot directory")

    project_path = root / "project.json"
    timeline_path = root / "timeline.otio"
    expected_project = state.get("project_sha256")
    expected_timeline = state.get("timeline_sha256")
    if not isinstance(expected_project, str) or len(expected_project) != 64:
        raise RuntimeError("project save manifest has an invalid project checksum")

    def matches(path: Path, expected: str | None) -> bool:
        if expected is None:
            return True
        try:
            return _digest(path.read_bytes()) == expected
        except OSError:
            return False

    if matches(project_path, expected_project) and matches(timeline_path, expected_timeline):
        return state, False

    try:
        project_bytes = (snapshot_dir / "project.json").read_bytes()
    except OSError as exc:
        raise RuntimeError("project save snapshot is missing; refusing a partial load") from exc
    if _digest(project_bytes) != expected_project:
        raise RuntimeError("project save snapshot checksum mismatch; refusing partial recovery")

    timeline_bytes = None
    if expected_timeline is not None:
        try:
            timeline_bytes = (snapshot_dir / "timeline.otio").read_bytes()
        except OSError as exc:
            raise RuntimeError("timeline save snapshot is missing; refusing partial recovery") from exc
        if _digest(timeline_bytes) != expected_timeline:
            raise RuntimeError("timeline save snapshot checksum mismatch; refusing partial recovery")

    _atomic_write(project_path, project_bytes)
    if timeline_bytes is not None:
        _atomic_write(timeline_path, timeline_bytes)
    return state, True


@dataclass
class MediaEntry:
    """One media asset known to the project."""
    id: str
    path: str  # absolute or project-relative
    kind: str = "video"  # video | audio | image | document
    proxy_path: str | None = None
    duration_seconds: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Project:
    """
    A filmtool project.

    Layout on disk (directory form):
        myproject/
          project.json      # this object's serialisation
          timeline.otio     # canonical OTIO
          media/            # optional local media copies
          proxies/          # generated proxies
    """
    name: str
    root: Path
    timeline: otio.schema.Timeline | None = None
    media: dict[str, MediaEntry] = field(default_factory=dict)
    fps: float = 30.0
    width: int = 1920
    height: int = 1080
    metadata: dict[str, Any] = field(default_factory=dict)
    recovery_performed: bool = False

    # ------------------------------------------------------------------
    # Construction / persistence
    # ------------------------------------------------------------------

    @classmethod
    def create(
        cls,
        root: Path,
        name: str | None = None,
        fps: float = 30.0,
        width: int = 1920,
        height: int = 1080,
    ) -> "Project":
        root = Path(root).resolve()
        root.mkdir(parents=True, exist_ok=True)
        (root / "media").mkdir(exist_ok=True)
        (root / "proxies").mkdir(exist_ok=True)
        proj = cls(
            name=name or root.name,
            root=root,
            timeline=otio.schema.Timeline(name=name or root.name),
            fps=fps,
            width=width,
            height=height,
        )
        # Ensure at least one empty video track
        if not proj.timeline.tracks:
            proj.timeline.tracks.append(
                otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
            )
        proj.save()
        return proj

    @classmethod
    def load(cls, root: Path) -> "Project":
        root = Path(root).resolve()
        meta_path = root / "project.json"
        otio_path = root / "timeline.otio"
        save_state, recovered = _recover_project_save(root)
        if not meta_path.exists():
            raise FileNotFoundError(f"No project.json in {root}")
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        timeline = None
        if not (save_state is not None and save_state.get("timeline_sha256") is None):
            if otio_path.exists():
                timeline = otio.adapters.read_from_file(str(otio_path))
        media = {
            mid: MediaEntry(**entry)
            for mid, entry in data.get("media", {}).items()
        }
        return cls(
            name=data.get("name", root.name),
            root=root,
            timeline=timeline,
            media=media,
            fps=data.get("fps", 30.0),
            width=data.get("width", 1920),
            height=data.get("height", 1080),
            metadata=data.get("metadata", {}),
            recovery_performed=recovered,
        )

    def save(self) -> None:
        """Persist a recoverable project snapshot and atomically replace canonical files."""
        self.root.mkdir(parents=True, exist_ok=True)
        metadata_dir = self.root / ".filmtool"
        if metadata_dir.is_symlink():
            raise ValueError("project metadata directory must not be a symlink")
        snapshots_dir = metadata_dir / "snapshots"
        if snapshots_dir.is_symlink():
            raise ValueError("project snapshots directory must not be a symlink")

        meta = {
            "name": self.name,
            "fps": self.fps,
            "width": self.width,
            "height": self.height,
            "metadata": self.metadata,
            "media": {
                mid: asdict(entry) for mid, entry in self.media.items()
            },
        }
        project_bytes = json.dumps(meta, indent=2, ensure_ascii=False).encode("utf-8")
        timeline_bytes = (
            otio.adapters.write_to_string(self.timeline, "otio_json").encode("utf-8")
            if self.timeline is not None else None
        )
        generation = uuid.uuid4().hex
        snapshot_dir = snapshots_dir / generation
        _atomic_write(snapshot_dir / "project.json", project_bytes)
        timeline_hash_value = None
        if timeline_bytes is not None:
            _atomic_write(snapshot_dir / "timeline.otio", timeline_bytes)
            timeline_hash_value = _digest(timeline_bytes)

        state = {
            "schema_version": 1,
            "generation": generation,
            "snapshot_dir": str(snapshot_dir.relative_to(self.root)),
            "project_sha256": _digest(project_bytes),
            "timeline_sha256": timeline_hash_value,
        }
        # Commit the snapshot manifest before replacing canonical files. A crash
        # between replacements is repaired by Project.load.
        _atomic_write(
            metadata_dir / "save_state.json",
            json.dumps(state, indent=2, ensure_ascii=False).encode("utf-8"),
        )
        _atomic_write(self.root / "project.json", project_bytes)
        if timeline_bytes is not None:
            _atomic_write(self.root / "timeline.otio", timeline_bytes)
        self.recovery_performed = False

    # ------------------------------------------------------------------
    # Media registry
    # ------------------------------------------------------------------

    def resolve_path(self, path: str) -> Path:
        p = Path(path)
        if p.is_absolute():
            return p
        return (self.root / p).resolve()

    def register_media(
        self,
        media_id: str,
        path: str | Path,
        kind: str = "video",
        **meta: Any,
    ) -> MediaEntry:
        path = Path(path)
        # Prefer project-relative storage in the registry
        try:
            rel = str(path.resolve().relative_to(self.root))
        except ValueError:
            rel = str(path.resolve())
        entry = MediaEntry(
            id=media_id,
            path=rel,
            kind=kind,
            metadata=dict(meta),
        )
        self.media[media_id] = entry
        return entry

    def media_abspath(self, media_id: str) -> Path:
        if media_id not in self.media:
            raise KeyError(f"Unknown media id: {media_id}")
        return self.resolve_path(self.media[media_id].path)

    def add_clip(self, path: str | Path) -> StageResult:
        """Append a whole media file to the first video (or audio) track."""
        src = Path(path).resolve()
        if not src.is_file():
            return StageResult.failed("add-clip", error=f"no such file: {src}")
        try:
            run = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries",
                 "stream=codec_type:format=duration", "-of", "json", str(src)],
                capture_output=True, text=True, check=True, timeout=30,
            )
            info = json.loads(run.stdout)
            is_image = src.suffix.lower() in {
                ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp"
            }
            duration_value = info.get("format", {}).get("duration")
            seconds = 5.0 if is_image else (
                float(duration_value) if duration_value not in (None, "N/A") else 0.0
            )
            kinds = {s["codec_type"] for s in info["streams"]}
        except (OSError, subprocess.SubprocessError, ValueError, KeyError) as e:
            return StageResult.failed("add-clip", error=f"cannot read media: {e}")
        frames = int(seconds * self.fps)
        if frames < 1 or not kinds & {"video", "audio"}:
            return StageResult.failed("add-clip", error="no usable video or audio")

        kind = ("image" if is_image else "video") if "video" in kinds else "audio"
        wanted = (otio.schema.TrackKind.Audio if kind == "audio"
                  else otio.schema.TrackKind.Video)
        track = next((t for t in self.timeline.tracks if t.kind == wanted), None)
        if track is None:
            self.timeline.tracks.append(
                otio.schema.Track(name=kind[0].upper() + "1", kind=wanted))
            track = self.timeline.tracks[-1]

        known = next((e for e in self.media.values()
                      if self.resolve_path(e.path).resolve() == src), None)
        if known is None:
            media_id, n = src.stem, 2
            while media_id in self.media:
                media_id, n = f"{src.stem}_{n}", n + 1
            known = self.register_media(media_id, src, kind=kind)
        track.append(otio.schema.Clip(
            name=known.id,
            media_reference=otio.schema.ExternalReference(target_url=known.path),
            source_range=otio.opentime.TimeRange(
                start_time=otio.opentime.RationalTime(0, self.fps),
                duration=otio.opentime.RationalTime(frames, self.fps)),
        ))
        self.save()
        return StageResult.procedural(
            "add-clip", data=known.id, seconds=frames / self.fps,
            track="audio" if kind == "audio" else "video", media_kind=kind,
        )

    # ------------------------------------------------------------------
    # Proxies
    # ------------------------------------------------------------------

    def generate_proxies(self, scale: int = 640) -> list[StageResult]:
        results: list[StageResult] = []
        proxy_dir = self.root / "proxies"
        proxy_dir.mkdir(exist_ok=True)
        self._register_timeline_media()
        for mid, entry in self.media.items():
            src = self.resolve_path(entry.path)
            if not src.exists():
                results.append(StageResult.skipped(
                    "proxy", reason=f"source missing: {src}"
                ))
                continue
            dst = proxy_dir / f"{mid}_proxy.mp4"
            result = generate_proxy(src, dst, scale=scale, fps=self.fps)
            if result.ok:
                entry.proxy_path = str(dst.relative_to(self.root))
            results.append(result)
        self.save()
        return results

    def _register_timeline_media(self) -> None:
        """Add external references found on the timeline to the registry."""
        if self.timeline is None:
            return
        known = {self.resolve_path(e.path).resolve() for e in self.media.values()}
        for track in self.timeline.tracks:
            for clip in track:
                if not isinstance(clip, otio.schema.Clip):
                    continue
                url = getattr(clip.media_reference, "target_url", None)
                if not url:
                    continue
                path = media_path(url, self.root).resolve()
                if path in known:
                    continue
                media_id, n = path.stem, 2
                while media_id in self.media:
                    media_id, n = f"{path.stem}_{n}", n + 1
                self.register_media(media_id, path)
                known.add(path)

    def set_camera_setup(self, setup: dict[str, Any]) -> None:
        """Store a JSON-safe camera setup in additive project metadata.

        Call save() explicitly to persist the updated project snapshot.
        """
        if not isinstance(setup, dict):
            raise ValueError("camera setup must be a dictionary")
        encoded = json.dumps(setup, sort_keys=True, allow_nan=False)
        self.metadata["camera_setup"] = json.loads(encoded)

    def get_camera_setup(self) -> dict[str, Any] | None:
        """Return a detached camera setup, or None for legacy projects."""
        value = self.metadata.get("camera_setup")
        return None if value is None else json.loads(json.dumps(value))

    # ------------------------------------------------------------------
    # Status helpers
    # ------------------------------------------------------------------

    def status(self) -> dict[str, Any]:
        dur = 0.0
        tracks = 0
        clips = 0
        if self.timeline is not None:
            dur = timeline_duration_seconds(self.timeline)
            tracks = len(list(self.timeline.tracks))
            for t in self.timeline.tracks:
                for c in t:
                    if isinstance(c, otio.schema.Clip):
                        clips += 1
        return {
            "name": self.name,
            "root": str(self.root),
            "fps": self.fps,
            "resolution": f"{self.width}x{self.height}",
            "duration_seconds": dur,
            "tracks": tracks,
            "clips": clips,
            "media_assets": len(self.media),
            "recovered_from_interrupted_save": self.recovery_performed,
            "timeline_hash": timeline_hash(self.timeline) if self.timeline else None,
        }
