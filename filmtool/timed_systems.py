"""Deterministic fault-injection and recovery replay for timed-system demos.

This is an offline digital simulation only. It never connects to hardware,
dispenses medication, or authorizes physical actuation.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from typing import Any, Iterable, Mapping

FAULTS = {
    "sensor_disconnect", "network_loss", "clock_uncertain",
    "door_stuck_open", "unauthorized_instruction", "power_interruption",
}


def _event_copy(event: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(event, Mapping):
        raise ValueError("each event must be an object")
    item = dict(event)
    at = item.get("at")
    if type(at) is not int or at < 0:
        raise ValueError("event 'at' must be a non-negative integer")
    kind = item.get("kind")
    if kind not in {"startup", "sample", "reminder", "door", "fault", "recover", "tick"}:
        raise ValueError("unsupported event kind")
    if kind in {"fault", "recover"} and item.get("fault") not in FAULTS:
        raise ValueError("unsupported fault identifier")
    return item


def run_timed_system_replay(events: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Replay timestamped events in stable order and return a hashed report.

    Equal-time events retain input order. Faults alter simulated state only.
    Recovery is explicit and never silently inferred from elapsed time.
    """
    if isinstance(events, (str, bytes, Mapping)):
        raise ValueError("events must be an iterable of event objects")
    ordered = [_event_copy(event) for event in events]
    ordered = [event for _, event in sorted(enumerate(ordered), key=lambda pair: (pair[1]["at"], pair[0]))]
    state = {
        "controller": "online", "clock_valid": True, "network": "online",
        "scheduler": "enabled", "sensor": "valid", "door": "closed",
        "power": "on", "pending_faults": [],
    }
    log: list[dict[str, Any]] = []

    def record(event: Mapping[str, Any], status: str, detail: str) -> None:
        log.append({"at": event["at"], "kind": event["kind"], "status": status, "detail": detail,
                    "state": deepcopy(state)})

    for event in ordered:
        kind = event["kind"]
        if kind == "startup":
            record(event, "ready", "Simulation controller initialized; local event replay enabled.")
        elif kind == "sample":
            if state["sensor"] != "valid":
                record(event, "fault", "Sensor unavailable; invalid data is not treated as normal.")
            else:
                record(event, "observed", "Synthetic sensor observation accepted for simulation.")
        elif kind == "reminder":
            if not state["clock_valid"] or state["power"] != "on" or state["scheduler"] != "enabled":
                record(event, "blocked", "Time-dependent reminder blocked because clock, power, or scheduler is unsafe.")
            elif event.get("acknowledged") is True:
                record(event, "acknowledged", "Reminder acknowledgement recorded; no physical action.")
            elif event.get("acknowledged") is False:
                record(event, "unconfirmed", "Reminder remains unconfirmed; approved notification policy only.")
            else:
                record(event, "invalid", "Acknowledgement is missing or not boolean.")
        elif kind == "door":
            opened = event.get("open")
            if type(opened) is not bool:
                record(event, "unknown", "Door state is invalid or unavailable.")
            else:
                state["door"] = "open" if opened else "closed"
                record(event, "warning" if opened else "closed",
                       "Door open; access event logged." if opened else "Door closure recorded.")
        elif kind == "fault":
            fault = event["fault"]
            if fault != "unauthorized_instruction" and fault not in state["pending_faults"]:
                state["pending_faults"].append(fault)
            if fault == "sensor_disconnect":
                state["sensor"] = "unavailable"
            elif fault == "network_loss":
                state["network"] = "offline"
            elif fault == "clock_uncertain":
                state["clock_valid"] = False
            elif fault == "door_stuck_open":
                state["door"] = "open"
            elif fault == "unauthorized_instruction":
                pass
            elif fault == "power_interruption":
                state["power"] = "off"
                state["controller"] = "recovering"
                state["scheduler"] = "disabled"
            record(event, "denied" if fault == "unauthorized_instruction" else "fault",
                   "Untrusted instruction rejected with no side effects." if fault == "unauthorized_instruction"
                   else f"Fault injected: {fault}.")
        elif kind == "recover":
            fault = event["fault"]
            if fault not in state["pending_faults"]:
                record(event, "no_op", "No matching active fault; recovery was not assumed.")
                continue
            state["pending_faults"].remove(fault)
            if fault == "sensor_disconnect":
                state["sensor"] = "valid"
            elif fault == "network_loss":
                state["network"] = "online"
            elif fault == "clock_uncertain":
                # Recovery requires explicit proof flag; never infer clock validity.
                if event.get("time_verified") is not True:
                    state["pending_faults"].append(fault)
                    record(event, "blocked", "Clock recovery requires explicit time_verified=true.")
                    continue
                state["clock_valid"] = True
            elif fault == "door_stuck_open":
                if event.get("closed_verified") is not True:
                    state["pending_faults"].append(fault)
                    record(event, "blocked", "Door recovery requires explicit closed_verified=true.")
                    continue
                state["door"] = "closed"
            elif fault == "unauthorized_instruction":
                pass
            elif fault == "power_interruption":
                if event.get("state_reconciled") is not True or not state["clock_valid"]:
                    state["pending_faults"].append(fault)
                    record(event, "blocked", "Power recovery requires state_reconciled=true and a verified clock.")
                    continue
                state["power"] = "on"
                state["controller"] = "online"
                state["scheduler"] = "enabled"
            record(event, "recovered", f"Explicit recovery accepted for {fault}.")
        else:  # tick
            record(event, "monitoring", "Local monitoring tick; no external I/O or actuation.")

    statuses: dict[str, int] = {}
    for item in log:
        statuses[item["status"]] = statuses.get(item["status"], 0) + 1
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "simulation_only": True,
        "hardware_connected": False,
        "physical_actions_performed": False,
        "medication_dispensed": False,
        "input_event_count": len(ordered),
        "processed_event_count": len(log),
        "status_counts": statuses,
        "final_state": state,
        "events": log,
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
    report["report_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return report
