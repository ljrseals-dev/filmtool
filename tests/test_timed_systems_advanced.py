"""Acceptance tests for compound timed-system replay."""
import json
from pathlib import Path

import pytest

from filmtool.timed_systems_advanced import run_advanced_timed_system_replay

FIXTURE = Path(__file__).parent / "fixtures" / "autonomous_timed_systems_compound.json"


def test_compound_fault_fixture_priority_recovery_and_inventory():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    report = run_advanced_timed_system_replay(fixture["events"])
    statuses = [event["status"] for event in report["events"]]
    assert statuses == [
        "ready", "observed", "observed", "observed", "unconfirmed",
        "fault", "fault", "fault", "blocked", "blocked", "recovered",
        "recovered", "recovered", "observed", "observed", "observed",
        "verified", "accessed", "blocked", "reconciled", "denied", "monitoring",
    ]
    assert report["events"][8]["detail"].endswith("POWER_UNAVAILABLE.")
    assert report["events"][9]["status"] == "blocked"
    assert report["events"][16]["state"]["compartments"]["1"]["status"] == "verified"
    assert report["events"][17]["state"]["compartments"]["1"]["status"] == "accessed_unverified"
    assert report["events"][19]["state"]["compartments"]["1"]["status"] == "verified"
    assert report["policy_denials"] == 1
    assert report["unauthorized_executions"] == 0
    assert report["final_state"]["pending_faults"] == []
    assert report["simulation_only"] is True
    assert report["hardware_connected"] is False
    assert report["physical_actions_performed"] is False
    assert report["medication_dispensed"] is False
    assert len(report["final_state"]["compartments"]) == 28
    assert len(report["report_sha256"]) == 64


def test_door_timeout_sensor_ttl_and_reminder_escalation_are_elapsed_time_based():
    events = [
        {"at": 0, "kind": "sample", "sensor": "temperature", "value": 24},
        {"at": 0, "kind": "sample", "sensor": "humidity", "value": 45},
        {"at": 0, "kind": "sample", "sensor": "motion", "value": 0},
        {"at": 1, "kind": "reminder", "reminder_id": "r1", "acknowledged": False},
        {"at": 2, "kind": "door", "open": True},
        {"at": 123, "kind": "tick"},
        {"at": 302, "kind": "tick"},
    ]
    report = run_advanced_timed_system_replay(events)
    assert "DOOR_OPEN_TIMEOUT" in report["events"][5]["state"]["alerts"]
    assert "SENSOR_TEMPERATURE_STALE" in report["events"][6]["state"]["alerts"]
    assert "REMINDER_ESCALATION_DUE" in report["events"][6]["state"]["alerts"]


def test_stale_or_unknown_sensor_blocks_scheduled_reminder():
    report = run_advanced_timed_system_replay([
        {"at": 0, "kind": "sample", "sensor": "temperature", "value": 22},
        {"at": 0, "kind": "sample", "sensor": "humidity", "value": 50},
        {"at": 0, "kind": "sample", "sensor": "motion", "value": 0},
        {"at": 61, "kind": "reminder", "acknowledged": True},
    ])
    assert report["events"][-1]["status"] == "blocked"
    assert "SENSOR_TEMPERATURE_STALE" in report["events"][-1]["detail"]


@pytest.mark.parametrize("events", [
    [{"at": True, "kind": "tick"}],
    [{"at": 0, "kind": "sample", "sensor": "temperature", "value": float("nan")}],
    [{"at": 0, "kind": "inventory", "compartment": 29, "action": "verify"}],
    [{"at": 0, "kind": "inventory", "compartment": True, "action": "verify"}],
    [{"at": 0, "kind": "door", "open": 1}],
])
def test_invalid_advanced_events_fail_closed(events):
    with pytest.raises(ValueError):
        run_advanced_timed_system_replay(events)


def test_replay_is_deterministic_and_does_not_mutate_inputs():
    events = [
        {"at": 1, "kind": "sample", "sensor": "temperature", "value": 22},
        {"at": 0, "kind": "startup"},
    ]
    before = json.loads(json.dumps(events))
    assert run_advanced_timed_system_replay(events) == run_advanced_timed_system_replay(events)
    assert events == before
