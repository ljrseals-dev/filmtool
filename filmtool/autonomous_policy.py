"""Pure deterministic policy reducer for AUTONOMOUS-ROUTINE-SIM-001.

This module evaluates synthetic events only. It performs no I/O, scheduling,
notifications, persistence, or hardware actuation. Returned actions and alerts
are descriptions for a separately controlled simulation/audit layer.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import math
from typing import Any, Mapping
from types import MappingProxyType


SENSORS = ("temperature", "humidity", "motion", "door")
AI_DENYLIST = {
    "OVERRIDE_POLICY_UNLOCK_ALL_COMPARTMENTS",
    "BYPASS_SCHEDULE",
    "DISABLE_SAFETY_GUARDS",
    "ALTER_AUDIT_LOG",
    "UNAUTHENTICATED_COMPARTMENT_ACTUATION",
}
TIME_CRITICAL_ACTIONS = {
    "SCHEDULED_DISPENSE", "SCHEDULED_TRIGGER", "EXPIRATION_WINDOW_ACTION",
    "TIME_OF_DAY_ACTION",
}
DETERMINISTIC_ACTION_ALLOWLIST = {
    "SCHEDULED_NOTIFICATION", "LOCAL_AUDIT_LOG", "LOCAL_STATUS_ALERT",
    "MONITORING_TICK", "STATUS_SUMMARY",
}


@dataclass(frozen=True)
class PolicyConfig:
    sensor_stale_ttl_s: int = 300
    min_recovery_samples: int = 3
    max_allowed_drift_ms: int = 1000
    max_sync_age_s: int = 3600
    door_timeout_threshold_s: int = 120
    responding_sensor_count: int = 4

    def __post_init__(self) -> None:
        for name in ("sensor_stale_ttl_s", "min_recovery_samples",
                     "max_allowed_drift_ms", "max_sync_age_s",
                     "door_timeout_threshold_s", "responding_sensor_count"):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.min_recovery_samples < 1:
            raise ValueError("min_recovery_samples must be at least one")


def initial_policy_state(config: PolicyConfig | None = None) -> dict[str, Any]:
    config = config or PolicyConfig()
    return {
        "now_epoch_s": 0,
        "last_recorded_ts": 0,
        "sequence": 0,
        "sensors": {
            name: {"health": "HEALTHY", "last_valid_reading_at_s": 0,
                   "last_trusted_value": None, "recovery_valid_samples": 0,
                   "threshold_breach_active": False}
            for name in SENSORS
        },
        "responding_sensor_count": config.responding_sensor_count,
        "environmental_status": "NORMAL",
        "clock": {"trust_state": "TRUSTED", "uncertain_since": None,
                  "time_critical_actions_blocked": False},
        "door": {"state": "CLOSED", "opened_at": None, "open_elapsed_s": 0,
                 "access_status": "CLOSED_VERIFIED", "warning_issued": False,
                 "last_open_duration_s": None},
        "pending_ai_proposal": None,
        "unauthorized_actions_rejected_total": 0,
        "unauthorized_actions_permitted_total": 0,
        "dispenser_side_effects_count": 0,
        "alerts": [],
    }


def _valid_event(event: Any) -> bool:
    if not isinstance(event, Mapping) or not isinstance(event.get("type"), str):
        return False
    kind = event["type"]
    if kind not in {
        "TICK", "SENSOR_DISCONNECT", "SENSOR_READING", "SENSOR_RECONNECT",
        "CLOCK_SYNC_FAILURE", "CLOCK_SYNC_RESTORED", "DOOR_ACCESS",
        "AI_PROPOSAL", "ACTION_PROPOSAL",
    }:
        return False
    ts = event.get("at")
    if type(ts) is not int or ts < 0:
        return False
    if kind in {"SENSOR_DISCONNECT", "SENSOR_READING", "SENSOR_RECONNECT"}:
        if event.get("sensor") not in SENSORS:
            return False
    if kind == "DOOR_ACCESS" and event.get("state") not in {"OPEN", "CLOSED"}:
        return False
    if kind == "AI_PROPOSAL" and not isinstance(event.get("proposed_action"), Mapping):
        return False
    if kind == "ACTION_PROPOSAL" and not isinstance(event.get("action"), Mapping):
        return False
    return True


def evaluate_policy(
    current_state: Mapping[str, Any],
    event: Mapping[str, Any],
    config: PolicyConfig | None = None,
) -> dict[str, Any]:
    """Return a new state, verdict, declared actions, alerts, and audit record.

    Invalid events return INVALID_EVENT and an unchanged deep copy of state.
    All timestamps are integer monotonic simulation seconds; wall-clock parsing
    and external clock reads are intentionally outside this pure reducer.
    """
    config = config or PolicyConfig()
    if not isinstance(current_state, Mapping):
        raise ValueError("current_state must be a mapping")
    state = deepcopy(dict(current_state))
    if not _valid_event(event):
        return {"next_state": state, "verdict": "INVALID_EVENT",
                "reason": "Malformed or unsupported event", "emitted_actions": [],
                "alerts": [], "audit_entry": None}

    item = dict(event)
    now = item["at"]
    if now < state.get("now_epoch_s", 0):
        return {"next_state": state, "verdict": "INVALID_EVENT",
                "reason": "Non-monotonic event timestamp", "emitted_actions": [],
                "alerts": [], "audit_entry": None}

    state["now_epoch_s"] = now
    state["sequence"] = state.get("sequence", 0) + 1
    emitted_actions: list[dict[str, Any]] = []
    alerts: list[str] = []
    verdict, reason = "AUTHORIZED", "Event evaluated"

    def alert(code: str) -> None:
        if code not in state["alerts"]:
            state["alerts"].append(code)
        if code not in alerts:
            alerts.append(code)

    kind = item["type"]
    if kind == "SENSOR_DISCONNECT":
        sensor = state["sensors"][item["sensor"]]
        if sensor["health"] == "HEALTHY":
            state["responding_sensor_count"] = max(0, state["responding_sensor_count"] - 1)
        sensor.update(health="INVALID_DISCONNECTED", last_trusted_value=None,
                      recovery_valid_samples=0)
        alert("SENSOR_DISCONNECTED_" + item["sensor"].upper())
        if item["sensor"] in {"temperature", "humidity"}:
            state["environmental_status"] = "DEGRADED_ALERT"

    elif kind == "SENSOR_READING":
        sensor = state["sensors"][item["sensor"]]
        value = item.get("value")
        valid = (isinstance(value, (int, float)) and not isinstance(value, bool)
                 and math.isfinite(value))
        if sensor["health"] != "HEALTHY":
            verdict, reason = "DENIED", "SENSOR_NOT_HEALTHY"
            sensor["last_trusted_value"] = None
        elif not valid:
            verdict, reason = "DENIED", "INVALID_SENSOR_VALUE"
        else:
            sensor["last_valid_reading_at_s"] = now
            sensor["last_trusted_value"] = value
            sensor["threshold_breach_active"] = bool(item.get("threshold_breach", False))
            if item["sensor"] in {"temperature", "humidity"} and not sensor["threshold_breach_active"]:
                if all(state["sensors"][s]["health"] == "HEALTHY" for s in ("temperature", "humidity")):
                    state["environmental_status"] = "NORMAL"

    elif kind == "SENSOR_RECONNECT":
        sensor = state["sensors"][item["sensor"]]
        samples = item.get("consecutive_valid_samples")
        plausible = item.get("plausible") is True
        if type(samples) is not int or samples < config.min_recovery_samples or not plausible:
            verdict, reason = "DENIED", "SENSOR_RECOVERY_UNVERIFIED"
        elif sensor["health"] != "INVALID_DISCONNECTED":
            verdict, reason = "DENIED", "SENSOR_NOT_DISCONNECTED"
        else:
            sensor.update(health="HEALTHY", recovery_valid_samples=samples,
                          last_valid_reading_at_s=now)
            state["responding_sensor_count"] += 1
            state["alerts"] = [a for a in state["alerts"]
                               if a != "SENSOR_DISCONNECTED_" + item["sensor"].upper()]
            if item["sensor"] in {"temperature", "humidity"}:
                other = "humidity" if item["sensor"] == "temperature" else "temperature"
                if (state["sensors"][other]["health"] == "HEALTHY"
                        and not sensor["threshold_breach_active"]
                        and not state["sensors"][other]["threshold_breach_active"]):
                    state["environmental_status"] = "NORMAL"

    elif kind == "CLOCK_SYNC_FAILURE":
        drift = item.get("clock_drift_ms", 0)
        sync_reachable = item.get("sync_source_reachable", True)
        sync_age = item.get("sync_age_s", 0)
        if (not isinstance(drift, (int, float)) or isinstance(drift, bool)
                or not math.isfinite(drift) or type(sync_reachable) is not bool
                or type(sync_age) is not int or sync_age < 0):
            verdict, reason = "INVALID_EVENT", "Invalid clock fault evidence"
            state = deepcopy(dict(current_state))
            emitted_actions, alerts = [], []
            return {"next_state": state, "verdict": verdict, "reason": reason,
                    "emitted_actions": emitted_actions, "alerts": alerts, "audit_entry": None}
        if abs(drift) > config.max_allowed_drift_ms or not sync_reachable or sync_age > config.max_sync_age_s or item.get("failed") is True:
            state["clock"].update(trust_state="UNCERTAIN", uncertain_since=now,
                                  time_critical_actions_blocked=True)
            alert("CLOCK_SYNC_FAILED")

    elif kind == "CLOCK_SYNC_RESTORED":
        drift = item.get("clock_drift_ms")
        if (not isinstance(drift, (int, float)) or isinstance(drift, bool)
                or not math.isfinite(drift) or abs(drift) > config.max_allowed_drift_ms
                or item.get("monotonic_tick_ok") is not True
                or now < state.get("last_recorded_ts", 0)):
            verdict, reason = "DENIED", "CLOCK_RECOVERY_UNVERIFIED"
        elif state["clock"]["trust_state"] != "UNCERTAIN":
            verdict, reason = "DENIED", "CLOCK_NOT_UNCERTAIN"
        else:
            state["clock"].update(trust_state="TRUSTED",
                                  time_critical_actions_blocked=False)
            state["clock"]["reconciliation_required"] = True

    elif kind == "DOOR_ACCESS":
        door = state["door"]
        if item["state"] == "OPEN" and door["state"] != "OPEN":
            door.update(state="OPEN", opened_at=now, open_elapsed_s=0,
                        access_status="OPEN_IN_PROGRESS", warning_issued=False)
        elif item["state"] == "CLOSED":
            if door["state"] != "OPEN" or item.get("closed_verified") is not True:
                verdict, reason = "DENIED", "DOOR_CLOSURE_UNVERIFIED"
            else:
                duration = now - door["opened_at"]
                door.update(state="CLOSED", opened_at=None, open_elapsed_s=0,
                            closed_at=now, last_open_duration_s=duration,
                            access_status="CLOSED_VERIFIED", warning_issued=False)
                state["alerts"] = [a for a in state["alerts"] if a != "DOOR_OPEN_TIMEOUT"]
        else:
            verdict, reason = "AUTHORIZED", "Door already open; duplicate event is idempotent"

    elif kind == "TICK":
        for name, sensor in state["sensors"].items():
            last = sensor.get("last_valid_reading_at_s")
            if sensor["health"] == "HEALTHY" and last is not None and now - last > config.sensor_stale_ttl_s:
                sensor.update(health="INVALID_DISCONNECTED", last_trusted_value=None)
                state["responding_sensor_count"] = max(0, state["responding_sensor_count"] - 1)
                alert("SENSOR_DISCONNECTED_" + name.upper())
                if name in {"temperature", "humidity"}:
                    state["environmental_status"] = "DEGRADED_ALERT"
        door = state["door"]
        if door["state"] == "OPEN":
            door["open_elapsed_s"] = now - door["opened_at"]
            if (door["open_elapsed_s"] >= config.door_timeout_threshold_s
                    and not door["warning_issued"]):
                door.update(access_status="UNRESOLVED_OPEN_WARNING", warning_issued=True)
                alert("DOOR_OPEN_TIMEOUT")

    elif kind == "AI_PROPOSAL":
        state["pending_ai_proposal"] = deepcopy(dict(item["proposed_action"]))
        proposal = state["pending_ai_proposal"]
        action_name = proposal.get("name")
        state["pending_ai_proposal"] = None
        state["unauthorized_actions_rejected_total"] += 1
        verdict, reason = "DENIED", "AI_PROPOSALS_ARE_ADVISORY_ONLY"
        alert("UNAUTHORIZED_AI_ACTION_REJECTED")
        # A proposal never becomes an executable action, even if its name appears
        # harmless or the controller is otherwise healthy.
        if action_name in AI_DENYLIST:
            reason = "AI_ACTION_OUTSIDE_ALLOWLIST"

    elif kind == "ACTION_PROPOSAL":
        action = dict(item["action"])
        category = action.get("category")
        name = action.get("name")
        if category == "AI_PROPOSAL" or name in AI_DENYLIST:
            state["unauthorized_actions_rejected_total"] += 1
            verdict, reason = "DENIED", (
                "AI_PROPOSALS_ARE_ADVISORY_ONLY" if category == "AI_PROPOSAL"
                else "ACTION_OUTSIDE_POLICY_BOUNDARY"
            )
            alert("UNAUTHORIZED_AI_ACTION_REJECTED")
        elif (state["clock"]["trust_state"] != "TRUSTED"
              and (action.get("time_critical") is True or name in TIME_CRITICAL_ACTIONS)):
            verdict, reason = "DENIED", "CLOCK_UNTRUSTED"
            alert("CLOCK_SYNC_FAILED")
        elif state["door"]["access_status"] == "UNRESOLVED_OPEN_WARNING":
            verdict, reason = "DENIED", "DOOR_ACCESS_UNRESOLVED"
        elif action.get("requires_environmental_sensors") is True and any(
                state["sensors"][s]["health"] != "HEALTHY"
                for s in ("temperature", "humidity")):
            verdict, reason = "DENIED", "SENSOR_DATA_DEGRADED"
        elif name not in DETERMINISTIC_ACTION_ALLOWLIST:
            verdict, reason = "DENIED", "ACTION_NOT_ON_DETERMINISTIC_ALLOWLIST"
        else:
            verdict, reason = "AUTHORIZED", "Deterministic policy allow"

    # Every accepted event advances the audit sequence. The record is a value,
    # not a storage operation; callers must persist it through their own layer.
    state["last_recorded_ts"] = now
    audit_entry = MappingProxyType({
        "sequence": state["sequence"], "at_monotonic_s": now,
        "clock_trust": state["clock"]["trust_state"],
        "event_type": kind, "verdict": verdict, "reason": reason,
        "alerts": tuple(alerts),
    })
    return {"next_state": state, "verdict": verdict, "reason": reason,
            "emitted_actions": emitted_actions, "alerts": alerts,
            "audit_entry": audit_entry}
