"""Explicit-registry worker for durable Filmtool media jobs."""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .jobs import JobQueue

Handler = Callable[[dict[str, Any], Callable[[], bool]], Any]
LOG = logging.getLogger("filmtool.jobs")


class JobWorker:
    def __init__(self, queue: JobQueue, worker_id: str, handlers: dict[str, Handler]) -> None:
        if not handlers or any(not isinstance(k, str) or not callable(v) for k, v in handlers.items()):
            raise ValueError("handlers must be a non-empty explicit mapping of job types to callables")
        self.queue, self.worker_id, self.handlers = queue, worker_id, dict(handlers)

    def run_once(self) -> bool:
        job = self.queue.claim(self.worker_id)
        if job is None:
            return False
        handler = self.handlers.get(job["job_type"])
        if handler is None:
            self.queue.fail(job["id"], self.worker_id, "unsupported_job_type",
                            "No worker handler is registered for this job type")
            return True
        cancelled = lambda: self.queue.is_cancel_requested(job["id"], self.worker_id)
        heartbeat_stop = threading.Event()

        def renew_lease() -> None:
            interval = max(1.0, self.queue.lease_seconds / 3)
            while not heartbeat_stop.wait(interval):
                if not self.queue.heartbeat(job["id"], self.worker_id):
                    return

        heartbeat = threading.Thread(target=renew_lease, name=f"filmtool-lease-{job['id'][:8]}", daemon=True)
        heartbeat.start()
        try:
            if cancelled():
                self.queue.fail(job["id"], self.worker_id, "cancelled", "Cancellation requested before execution")
                return True
            result = handler(job["payload"], cancelled)
            if cancelled() or (isinstance(result, dict) and result.get("cancelled")):
                self.queue.complete(job["id"], self.worker_id, {"cancelled": True})
            else:
                self.queue.complete(job["id"], self.worker_id, result)
        except Exception as exc:  # worker boundary: persist bounded error, keep process alive
            LOG.exception("media job %s failed", job["id"])
            self.queue.fail(job["id"], self.worker_id, type(exc).__name__, str(exc))
        finally:
            heartbeat_stop.set()
            heartbeat.join(timeout=2)
        return True

    def serve(self, *, poll_seconds: float = 0.5, stop: threading.Event | None = None) -> None:
        if not 0.05 <= poll_seconds <= 30:
            raise ValueError("poll_seconds must be between 0.05 and 30 seconds")
        stop_event = stop or threading.Event()
        while not stop_event.is_set():
            if not self.run_once():
                stop_event.wait(poll_seconds)


def build_default_handlers(*, allowed_input_roots: list[str], output_root: str) -> dict[str, Handler]:
    """Build a conservative handler allowlist; paths must remain inside configured roots."""
    roots = [Path(root).expanduser().resolve(strict=True) for root in allowed_input_roots]
    destination_root = Path(output_root).expanduser().resolve()
    destination_root.mkdir(parents=True, exist_ok=True)

    def safe_input(value: Any) -> Path:
        if not isinstance(value, str) or not value:
            raise ValueError("input path must be a non-empty string")
        raw = Path(value).expanduser()
        if raw.is_symlink():
            raise ValueError("input path must not be a symlink")
        path = raw.resolve(strict=True)
        if not path.is_file() or not any(path.is_relative_to(root) for root in roots):
            raise ValueError("input path must be a regular file inside an allowed input root")
        return path

    def inspect_video(payload: dict[str, Any], cancelled: Callable[[], bool]) -> Any:
        if cancelled():
            return {"cancelled": True}
        from .video import inspect_video as inspect
        return inspect(safe_input(payload.get("path")))

    def list_frames(payload: dict[str, Any], cancelled: Callable[[], bool]) -> Any:
        if cancelled():
            return {"cancelled": True}
        from .video import list_video_frames
        path = safe_input(payload.get("path"))
        stream_index = payload.get("stream_index", 0)
        if isinstance(stream_index, bool) or not isinstance(stream_index, int) or stream_index < 0:
            raise ValueError("stream_index must be a non-negative integer")
        frames = list_video_frames(path, stream_index=stream_index)
        limit = 2000
        return {
            "frames": [frame.to_dict() for frame in frames[:limit]],
            "total_frames": len(frames),
            "truncated": len(frames) > limit,
        }

    def render_sprites(payload: dict[str, Any], cancelled: Callable[[], bool]) -> Any:
        if cancelled():
            return {"cancelled": True}
        frames_path = safe_input(payload.get("frames_json"))
        if frames_path.stat().st_size > 16 * 1024 * 1024:
            raise ValueError("pose JSON input exceeds the 16 MiB limit")
        import json
        frames = json.loads(frames_path.read_text(encoding="utf-8"))
        if not isinstance(frames, list):
            raise ValueError("frames_json must contain a JSON array")
        name = payload.get("output_name")
        if not isinstance(name, str) or not name.endswith(".png") or Path(name).name != name:
            raise ValueError("output_name must be a simple PNG filename")
        from .sprite_sheet import render_pose_sprite_sheet
        return render_pose_sprite_sheet(
            frames, destination_root / name,
            columns=payload.get("columns", 4),
            cell_size=tuple(payload.get("cell_size", [256, 256])),
            view=payload.get("view", "isometric"),
        )

    def simulate_sprites(payload: dict[str, Any], cancelled: Callable[[], bool]) -> Any:
        if cancelled():
            return {"cancelled": True}
        name = payload.get("output_name", "sprite-simulation")
        if not isinstance(name, str) or not name or Path(name).name != name or name in {".", ".."}:
            raise ValueError("output_name must be a simple directory name")
        from .sprite_sim import run_sprite_generation_simulation
        return run_sprite_generation_simulation(
            destination_root / name,
            frame_count=payload.get("frame_count", 24),
            fps=payload.get("fps", 12),
            columns=payload.get("columns", 6),
            cell_size=payload.get("cell_size", 192),
            view=payload.get("view", "isometric"),
            cancelled=cancelled,
        )

    return {
        "video.inspect": inspect_video,
        "video.list_frames": list_frames,
        "pose.render_sprite_sheet": render_sprites,
        "pose.simulate_sprite_generation": simulate_sprites,
    }
