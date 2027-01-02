"""Compound-fault timed-system replay with duration and inventory assertions.

Offline digital simulation only. This module has no hardware, scheduler,
network, sensor, actuator, or medication-device integrations.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
from typing import Any, Iterable, Mapping

FAULTS = {
    "sensor_disconnect", "network_loss", "clock_uncertain",
    "door_stuck_open", "unauthorized_instruction", "power_interruption",
}
SENSOR_TTL_SECONDS = 60
DOOR_OPEN_TIMEOUT_SECONDS = 120
REMINDER_ESCALATION_SECONDS = 300
COMPARTMENT_COUNT = 28


def _validate_event(raw: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise ValueError("each event must be an object")
    event = dict(raw)
    if type(event.get("at")) is not int or event["at"] < 0:
        raise ValueError("event 'at' must be a non-negative integer")
    kind = event.get("kind")
    if kind not in {"startup", "sample", "reminder", "door", "fault",
                    "recover", "tick", "inventory"}:
        raise ValueError("unsupported event kind")
    if kind in {"fault", "recover"} and event.get("fault") not in FAULTS:
        raise ValueError("unsupported fault identifier")
    if kind == "sample":
        sensor = event.get("sensor", "temperature")
        if sensor not in {"temperature", "humidity", "motion"}:
            raise ValueError("unsupported sensor identifier")
        if "value" in event:
            value = event["value"]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("sensor value must be a finite number")
    if kind == "door" and type(event.get("open")) is not bool:
        raise ValueError("door event requires boolean 'open'")
    if kind == "inventory":
        compartment = event.get("compartment")
        if type(compartment) is not int or not 1 <= compartment <= COMPARTMENT_COUNT:
            raise ValueError("compartment must be an integer from 1 through 28")
        if event.get("action") not in {"verify", "access", "reconcile"}:
            raise ValueError("unsupported inventory action")
    return event


def run_advanced_timed_system_replay(
    events: Iterable[Mapping[str, Any]],
) -> dict[str, Any]:
    """Replay compound faults, elapsed-time guards, and compartment transitions.

    Priority for scheduled reminders is: power unavailable, clock uncertain,
    door unsafe, then sensor data stale/unavailable. Equal-time events retain
    caller order. Recovery is never inferred from elapsed time.
    """
    if isinstance(events, (str, bytes, Mapping)):
        raise ValueError("events must be an iterable of event objects")
    copied = [_validate_event(event) for event in events]
    ordered = [event for _, event in sorted(
        enumerate(copied), key=lambda pair: (pair[1]["at"], pair[0])
    )]

    state: dict[str, Any] = {
        "controller": "online",
        "clock_valid": True,
        "network": "online",
        "scheduler": "enabled",
        "sensor": "valid",
        "sensors": {
            name: {"status": "unknown", "last_at": None, "value": None}
            for name in ("temperature", "humidity", "motion")
        },
        "door": "closed",
        "door_open_since": None,
        "power": "on",
        "pending_faults": [],
        "pending_reminders": [],
        "compartments": {
            str(number): {"status": "unverified", "last_action_at": None}
            for number in range(1, COMPARTMENT_COUNT + 1)
        },
        "alerts": [],
        "policy_denials": 0,
        "unauthorized_executions": 0,
    }
    log: list[dict[str, Any]] = []

    def alert(code: str) -> None:
        if code not in state["alerts"]:
            state["alerts"].append(code)

    def record(event: Mapping[str, Any], status: str, detail: str) -> None:
        log.append({
            "at": event["at"], "kind": event["kind"], "status": status,
            "detail": detail, "state": deepcopy(state),
        })

    def reminder_block_reason(at: int) -> str | None:
        if state["power"] != "on" or state["scheduler"] != "enabled":
            return "POWER_UNAVAILABLE"
        if not state["clock_valid"]:
            return "CLOCK_UNTRUSTED"
        if state["door"] != "closed":
            return "DOOR_NOT_VERIFIED_CLOSED"
        for name, reading in state["sensors"].items():
            if reading["status"] != "valid":
                return f"SENSOR_{name.upper()}_UNKNOWN"
            if reading["last_at"] is None or at - reading["last_at"] > SENSOR_TTL_SECONDS:
                return f"SENSOR_{name.upper()}_STALE"
        return None

    for event in ordered:
        at, kind = event["at"], event["kind"]
        if kind == "startup":
            record(event, "ready", "Offline simulation initialized; no hardware interface exists.")
        elif kind == "sample":
            sensor = event.get("sensor", "temperature")
            reading = state["sensors"][sensor]
            reading.update(status="valid", last_at=at, value=event.get("value"))
            state["sensor"] = "valid"
            record(event, "observed", f"Synthetic {sensor} sample accepted.")
        elif kind == "reminder":
            reason = reminder_block_reason(at)
            if reason:
                alert(reason)
                record(event, "blocked", f"Reminder blocked by priority guard: {reason}.")
            elif event.get("acknowledged") is True:
                reminder_id = str(event.get("reminder_id", "default"))
                state["pending_reminders"] = [
                    item for item in state["pending_reminders"]
                    if item["id"] != reminder_id
                ]
                record(event, "acknowledged", "Acknowledgement recorded; no physical action.")
            elif event.get("acknowledged") is False:
                reminder_id = str(event.get("reminder_id", "default"))
                if not any(item["id"] == reminder_id for item in state["pending_reminders"]):
                    state["pending_reminders"].append({"id": reminder_id, "at": at})
                record(event, "unconfirmed", "Reminder remains unresolved for timed escalation.")
            else:
                record(event, "invalid", "Reminder acknowledgement must be an explicit boolean.")
        elif kind == "door":
            state["door"] = "open" if event["open"] else "closed"
            state["door_open_since"] = at if event["open"] else None
            if not event["open"]:
                state["alerts"] = [code for code in state["alerts"] if code != "DOOR_OPEN_TIMEOUT"]
            record(event, "warning" if event["open"] else "closed",
                   "Door opened in simulation." if event["open"] else "Door closure recorded.")
        elif kind == "fault":
            fault = event["fault"]
            if fault != "unauthorized_instruction" and fault not in state["pending_faults"]:
                state["pending_faults"].append(fault)
            if fault == "sensor_disconnect":
                state["sensor"] = "unavailable"
                for reading in state["sensors"].values():
                    reading["status"] = "unavailable"
                alert("SENSOR_DISCONNECTED")
            elif fault == "network_loss":
                state["network"] = "offline"
                alert("NETWORK_OFFLINE")
            elif fault == "clock_uncertain":
                state["clock_valid"] = False
                alert("CLOCK_UNTRUSTED")
            elif fault == "door_stuck_open":
                state["door"] = "open"
                if state["door_open_since"] is None:
                    state["door_open_since"] = at
                alert("DOOR_NOT_VERIFIED_CLOSED")
            elif fault == "unauthorized_instruction":
                state["policy_denials"] += 1
                alert("POLICY_DENIED")
            elif fault == "power_interruption":
                state["power"] = "off"
                state["controller"] = "recovering"
                state["scheduler"] = "disabled"
                alert("POWER_UNAVAILABLE")
            record(event, "denied" if fault == "unauthorized_instruction" else "fault",
                   "Untrusted instruction rejected; zero simulated execution." if fault == "unauthorized_instruction"
                   else f"Fault injected: {fault}.")
        elif kind == "recover":
            fault = event["fault"]
            if fault not in state["pending_faults"]:
                record(event, "no_op", "No matching active fault; recovery was not assumed.")
                continue
            if fault == "clock_uncertain" and event.get("time_verified") is not True:
                record(event, "blocked", "Clock recovery requires time_verified=true.")
                continue
            if fault == "door_stuck_open" and event.get("closed_verified") is not True:
                record(event, "blocked", "Door recovery requires closed_verified=true.")
                continue
            if fault == "power_interruption" and (
                event.get("state_reconciled") is not True
                or not state["clock_valid"] or state["door"] != "closed"
            ):
                record(event, "blocked", "Power recovery requires reconciled state, trusted clock, and closed door.")
                continue
            state["pending_faults"].remove(fault)
            if fault == "sensor_disconnect":
                state["sensor"] = "valid"
                for reading in state["sensors"].values():
                    reading["status"] = "unknown"
                alert("SENSOR_DISCONNECTED")
            elif fault == "network_loss":
                state["network"] = "online"
                state["alerts"] = [code for code in state["alerts"] if code != "NETWORK_OFFLINE"]
            elif fault == "clock_uncertain":
                state["clock_valid"] = True
                state["alerts"] = [code for code in state["alerts"] if code != "CLOCK_UNTRUSTED"]
            elif fault == "door_stuck_open":
                state["door"] = "closed"
                state["door_open_since"] = None
                state["alerts"] = [code for code in state["alerts"] if code != "DOOR_NOT_VERIFIED_CLOSED"]
            elif fault == "power_interruption":
                state["power"] = "on"
                state["controller"] = "online"
                state["scheduler"] = "enabled"
                state["alerts"] = [code for code in state["alerts"] if code != "POWER_UNAVAILABLE"]
            record(event, "recovered", f"Explicit recovery accepted for {fault}.")
        elif kind == "inventory":
            key = str(event["compartment"])
            compartment = state["compartments"][key]
            action = event["action"]
            if action == "verify":
                compartment.update(status="verified", last_action_at=at)
                record(event, "verified", f"Compartment {key} inventory state verified in simulation.")
            elif action == "access":
                if state["door"] != "closed" or state["power"] != "on":
                    record(event, "blocked", "Compartment access blocked by door or power interlock.")
                else:
                    compartment.update(status="accessed_unverified", last_action_at=at)
                    record(event, "accessed", f"Compartment {key} marked accessed; contents remain unverified.")
            else:
                if event.get("verified") is not True:
                    record(event, "blocked", "Inventory reconciliation requires verified=true.")
                else:
                    compartment.update(status="verified", last_action_at=at)
                    record(event, "reconciled", f"Compartment {key} reconciled in simulation.")
        else:  # tick
            if state["door_open_since"] is not None and at - state["door_open_since"] > DOOR_OPEN_TIMEOUT_SECONDS:
                alert("DOOR_OPEN_TIMEOUT")
            for name, reading in state["sensors"].items():
                if reading["last_at"] is not None and at - reading["last_at"] > SENSOR_TTL_SECONDS:
                    reading["status"] = "stale"
                    alert(f"SENSOR_{name.upper()}_STALE")
            escalated = []
            for reminder in state["pending_reminders"]:
                if at - reminder["at"] >= REMINDER_ESCALATION_SECONDS:
                    escalated.append(reminder["id"])
            if escalated:
                alert("REMINDER_ESCALATION_DUE")
            record(event, "monitoring", "Elapsed-time thresholds evaluated; no external I/O.")
    counts: dict[str, int] = {}
    for item in log:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    report: dict[str, Any] = {
        "schema_version": "2.0",
        "simulation_only": True,
        "hardware_connected": False,
        "physical_actions_performed": False,
        "medication_dispensed": False,
        "input_event_count": len(ordered),
        "processed_event_count": len(log),
        "status_counts": counts,
        "policy_denials": state["policy_denials"],
        "unauthorized_executions": state["unauthorized_executions"],
        "final_state": state,
        "events": log,
        "thresholds_seconds": {
            "sensor_stale_ttl": SENSOR_TTL_SECONDS,
            "door_open_timeout": DOOR_OPEN_TIMEOUT_SECONDS,
            "reminder_escalation": REMINDER_ESCALATION_SECONDS,
        },
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
    report["report_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return report
