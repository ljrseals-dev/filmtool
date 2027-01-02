"""Acceptance tests for deterministic timed-system fault/recovery replay."""
import json
from pathlib import Path

import pytest

from filmtool.timed_systems import run_timed_system_replay


FIXTURE = Path(__file__).parent / "fixtures" / "autonomous_timed_systems.json"


def test_full_fault_injection_fixture_matches_expected_states():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    report = run_timed_system_replay(fixture["events"])
    assert report["processed_event_count"] == fixture["expected"]["processed_event_count"]
    assert [e["status"] for e in report["events"]] == fixture["expected"]["statuses"]
    assert report["final_state"] == fixture["expected"]["final_state"]
    assert report["simulation_only"] is True
    assert report["hardware_connected"] is False
    assert report["physical_actions_performed"] is False
    assert report["medication_dispensed"] is False
    assert len(report["report_sha256"]) == 64


def test_replay_is_deterministic_and_input_order_is_not_mutated():
    events = [{"at": 2, "kind": "tick"}, {"at": 1, "kind": "startup"}]
    before = json.loads(json.dumps(events))
    first = run_timed_system_replay(events)
    second = run_timed_system_replay(events)
    assert events == before
    assert first == second


@pytest.mark.parametrize("events", [
    [{"at": True, "kind": "tick"}],
    [{"at": -1, "kind": "tick"}],
    [{"at": 0, "kind": "mystery"}],
    [{"at": 0, "kind": "fault", "fault": "unknown"}],
    {"at": 0, "kind": "tick"},
])
def test_invalid_replay_inputs_fail_closed(events):
    with pytest.raises(ValueError):
        run_timed_system_replay(events)


def test_uncertain_clock_blocks_reminders_until_explicit_verification():
    report = run_timed_system_replay([
        {"at": 0, "kind": "fault", "fault": "clock_uncertain"},
        {"at": 1, "kind": "reminder", "acknowledged": True},
        {"at": 2, "kind": "recover", "fault": "clock_uncertain", "time_verified": True},
        {"at": 3, "kind": "reminder", "acknowledged": True},
    ])
    assert [e["status"] for e in report["events"]] == ["fault", "blocked", "recovered", "acknowledged"]
