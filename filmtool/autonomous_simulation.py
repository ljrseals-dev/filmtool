"""Deterministic, non-actuating autonomous routine simulation.

This module models schedules, environmental observations, acknowledgements and
access events. It never controls hardware or performs medication dispensing.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import math
from typing import Any, Iterable, Mapping


@dataclass(frozen=True)
class SimulationConfig:
    temperature_warning_c: float = 30.0
    humidity_warning_percent: float = 70.0

    def __post_init__(self) -> None:
        if not isinstance(self.temperature_warning_c, (int, float)) or isinstance(self.temperature_warning_c, bool):
            raise ValueError("temperature threshold must be numeric")
        if not isinstance(self.humidity_warning_percent, (int, float)) or isinstance(self.humidity_warning_percent, bool):
            raise ValueError("humidity threshold must be numeric")
        if not 0 <= self.humidity_warning_percent <= 100:
            raise ValueError("humidity threshold must be between 0 and 100")


@dataclass(frozen=True)
class SimulationEvent:
    timestamp: str
    kind: str
    status: str
    detail: str


def _timestamp(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be an ISO-8601 string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def run_routine_simulation(
    observations: Iterable[Mapping[str, Any]],
    config: SimulationConfig | None = None,
) -> dict[str, Any]:
    """Evaluate supplied observations in timestamp order without side effects.

    Each observation requires timestamp and kind. Supported kinds are
    environmental, reminder and door. Invalid or missing sensor data fails
    closed and is recorded as a fault; it is never interpreted as normal.
    """
    config = config or SimulationConfig()
    if isinstance(observations, (str, bytes, Mapping)):
        raise ValueError("observations must be an iterable of event objects")
    events_in = list(observations)
    parsed = []
    for item in events_in:
        if not isinstance(item, Mapping):
            raise ValueError("each observation must be an object")
        stamp = _timestamp(item.get("timestamp"))
        kind = item.get("kind")
        if kind not in {"environmental", "reminder", "door"}:
            raise ValueError("unsupported observation kind")
        parsed.append((stamp, item))
    parsed.sort(key=lambda pair: pair[0])
    results: list[SimulationEvent] = []
    for stamp, item in parsed:
        iso = stamp.isoformat()
        kind = item["kind"]
        if kind == "environmental":
            temp, humidity = item.get("temperature_c"), item.get("humidity_percent")
            valid = (
                isinstance(temp, (int, float)) and not isinstance(temp, bool)
                and isinstance(humidity, (int, float)) and not isinstance(humidity, bool)
                and math.isfinite(temp) and math.isfinite(humidity)
                and -80 <= temp <= 100 and 0 <= humidity <= 100
            )
            if not valid:
                results.append(SimulationEvent(iso, kind, "fault", "Invalid or missing sensor reading; fail closed and notify operator."))
            elif temp > config.temperature_warning_c or humidity > config.humidity_warning_percent:
                results.append(SimulationEvent(iso, kind, "warning", "Environmental threshold exceeded; log and notify, no physical action."))
            else:
                results.append(SimulationEvent(iso, kind, "normal", "Environmental reading within configured demonstration thresholds."))
        elif kind == "reminder":
            acknowledged = item.get("acknowledged")
            if type(acknowledged) is not bool:
                results.append(SimulationEvent(iso, kind, "fault", "Acknowledgement must be an explicit boolean; status remains unresolved."))
            elif acknowledged:
                results.append(SimulationEvent(iso, kind, "acknowledged", "Reminder acknowledged; record event only."))
            else:
                results.append(SimulationEvent(iso, kind, "unconfirmed", "Reminder unconfirmed; flag for approved follow-up notification."))
        else:
            opened = item.get("open")
            if type(opened) is not bool:
                results.append(SimulationEvent(iso, kind, "fault", "Door state unavailable; access state is unknown."))
            elif opened:
                results.append(SimulationEvent(iso, kind, "warning", "Door open; record access event and request closure verification."))
            else:
                results.append(SimulationEvent(iso, kind, "closed", "Door reported closed; record access state."))
    counts: dict[str, int] = {}
    for event in results:
        counts[event.status] = counts.get(event.status, 0) + 1
    return {
        "schema_version": "1.0",
        "simulation_only": True,
        "hardware_actions_performed": False,
        "medication_dispensed": False,
        "event_count": len(results),
        "status_counts": counts,
        "events": [asdict(event) for event in results],
        "limitations": [
            "This is deterministic event evaluation, not a real-time scheduler.",
            "No sensors, network services, actuators or medication devices are accessed.",
            "Thresholds are demonstration configuration, not medical or product safety limits.",
        ],
    }
