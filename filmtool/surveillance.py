"""Privacy-conscious motion-event detection and human review primitives.

No identity recognition, face processing, person classification or cross-camera
tracking is performed. Callers must supply frames from an authorized source.
"""
from __future__ import annotations

import hashlib
import json
import math
from uuid import uuid4
from fractions import Fraction
from typing import Any

from .provenance import append_event


class MotionDetector:
    """Frame-to-frame background motion detector with bounded, local state."""

    def __init__(self, *, threshold: float = 24.0, min_area: int = 500,
                 background_alpha: float = 0.02, morphology_kernel: int = 3) -> None:
        if not math.isfinite(threshold) or not 0 < threshold <= 255:
            raise ValueError("threshold must be finite and in (0, 255]")
        if isinstance(min_area, bool) or not isinstance(min_area, int) or min_area < 1:
            raise ValueError("min_area must be a positive integer")
        if not math.isfinite(background_alpha) or not 0 < background_alpha <= 1:
            raise ValueError("background_alpha must be finite and in (0, 1]")
        if isinstance(morphology_kernel, bool) or not isinstance(morphology_kernel, int) or morphology_kernel < 1 or morphology_kernel % 2 == 0:
            raise ValueError("morphology_kernel must be a positive odd integer")
        self.threshold = float(threshold)
        self.min_area = min_area
        self.background_alpha = float(background_alpha)
        self.morphology_kernel = morphology_kernel
        self._background = None
        self._last_timestamp: Fraction | None = None
        self._shape: tuple[int, int] | None = None

    def update(self, frame: Any, *, frame_index: int, pts: int, time_base: str,
               project_root: str | None = None, camera_label: str | None = None) -> list[dict[str, Any]]:
        """Process one BGR/RGB/grayscale uint8 frame with its source presentation timestamp."""
        try:
            import cv2
            import numpy as np
        except ImportError as exc:
            raise RuntimeError("motion detection requires NumPy and OpenCV; install Filmtool pose extras") from exc
        if isinstance(frame_index, bool) or not isinstance(frame_index, int) or frame_index < 0:
            raise ValueError("frame_index must be a non-negative integer")
        if isinstance(pts, bool) or not isinstance(pts, int):
            raise ValueError("pts must be an integer presentation timestamp")
        try:
            timestamp = Fraction(pts) * Fraction(time_base)
        except (ValueError, ZeroDivisionError, TypeError) as exc:
            raise ValueError("time_base must be a valid rational value") from exc
        if self._last_timestamp is not None and timestamp <= self._last_timestamp:
            raise ValueError("surveillance frames must arrive in strictly increasing presentation order")
        image = np.asarray(frame)
        if image.dtype != np.uint8:
            raise ValueError("motion frames must use uint8 pixels")
        if image.ndim == 2:
            gray = image
        elif image.ndim == 3 and image.shape[2] in (3, 4):
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY if image.shape[2] == 3 else cv2.COLOR_BGRA2GRAY)
        else:
            raise ValueError("frame must be grayscale or a 3/4-channel image")
        if gray.size == 0 or gray.shape[0] * gray.shape[1] > 16_777_216:
            raise ValueError("frame must be non-empty and no larger than 16 megapixels")
        if self._shape is not None and gray.shape != self._shape:
            raise ValueError("frame dimensions changed; create a new detector for the new stream")
        self._last_timestamp = timestamp
        self._shape = gray.shape
        if self._background is None:
            self._background = gray.astype(np.float32)
            return []
        difference = cv2.absdiff(gray.astype(np.float32), self._background)
        _, mask = cv2.threshold(difference, self.threshold, 255, cv2.THRESH_BINARY)
        mask = mask.astype(np.uint8)
        if self.morphology_kernel > 1:
            kernel = np.ones((self.morphology_kernel, self.morphology_kernel), np.uint8)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        count, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        frame_hash = hashlib.sha256(np.ascontiguousarray(image).tobytes()).hexdigest()
        events = []
        for label in range(1, count):
            x, y, width, height, area = (int(v) for v in stats[label])
            if area < self.min_area:
                continue
            event = {
                "event_id": f"motion-{uuid4()}",
                "event_type": "motion_region",
                "review_status": "pending",
                "frame_index": frame_index,
                "pts": pts,
                "time_base": str(Fraction(time_base)),
                "timestamp_seconds": float(timestamp),
                "camera_label": camera_label,
                "bounding_box_xywh": [x, y, width, height],
                "changed_pixel_area": area,
                "motion_fraction": area / float(gray.shape[0] * gray.shape[1]),
                "frame_sha256": frame_hash,
                "classification": "unclassified_motion",
                "human_review_required": True,
            }
            if project_root is not None:
                details = json.dumps(event, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
                record = append_event(
                    project_root, "surveillance.motion_event_detected",
                    artifact_id=event["event_id"], source_sha256=frame_hash,
                    output_sha256=hashlib.sha256(details).hexdigest(), details=event,
                )
                event["provenance_event_hash"] = record["event_hash"]
            events.append(event)
        cv2.accumulateWeighted(gray, self._background, self.background_alpha)
        return events


def review_motion_event(project_root: str, event: dict[str, Any], *,
                        decision: str, reviewer_note: str = "") -> dict[str, Any]:
    """Record an explicit human review decision; no automatic classification."""
    allowed = {"confirm_motion", "dismiss_motion", "needs_context"}
    if decision not in allowed:
        raise ValueError(f"decision must be one of {sorted(allowed)}")
    if not isinstance(event, dict) or not isinstance(event.get("event_id"), str) or not event["event_id"]:
        raise ValueError("event must contain a non-empty event_id")
    if not isinstance(reviewer_note, str):
        raise ValueError("reviewer_note must be text")
    details = {
        "event_id": event["event_id"],
        "decision": decision,
        "reviewer_note": reviewer_note,
        "human_reviewed": True,
        "automated_identity_inference": False,
    }
    encoded = json.dumps(details, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return append_event(
        project_root, "surveillance.review_decision",
        artifact_id=event["event_id"],
        source_sha256=event.get("frame_sha256"),
        output_sha256=hashlib.sha256(encoded).hexdigest(),
        details=details,
    )
