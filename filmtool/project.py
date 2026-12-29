"""Project model: timeline + media root + proxy map + persistence."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

import opentimelineio as otio

from .paths import media_path
from .proxy import generate_proxy
from .stage import StageResult
from .timeline import timeline_hash, timeline_duration_seconds


@dataclass
class MediaEntry:
    """One media asset known to the project."""
    id: str
    path: str  # absolute or project-relative
    kind: str = "video"  # video | audio | image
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
        if not meta_path.exists():
            raise FileNotFoundError(f"No project.json in {root}")
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        timeline = None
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
        )

    def save(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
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
        (self.root / "project.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8"
        )
        if self.timeline is not None:
            otio.adapters.write_to_file(
                self.timeline, str(self.root / "timeline.otio")
            )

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
            "timeline_hash": timeline_hash(self.timeline) if self.timeline else None,
        }
