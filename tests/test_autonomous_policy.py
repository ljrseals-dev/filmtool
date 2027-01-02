"""Regression tests for AUTONOMOUS-ROUTINE-SIM-001 policy guards."""
from copy import deepcopy

import pytest

from filmtool.autonomous_policy import (
    PolicyConfig, evaluate_policy, initial_policy_state,
)


def apply(state, event, config=None):
    return evaluate_policy(state, event, config)


def test_invalid_event_is_side_effect_free_and_does_not_advance_sequence():
    state = initial_policy_state()
    before = deepcopy(state)
    result = apply(state, {"type": "TICK", "at": True})
    assert result["verdict"] == "INVALID_EVENT"
    assert result["next_state"] == before
    assert result["emitted_actions"] == []
    assert result["audit_entry"] is None


def test_sensor_disconnect_invalidates_live_value_and_is_idempotent():
    state = initial_policy_state()
    state["sensors"]["temperature"]["last_trusted_value"] = 22.5
    first = apply(state, {"type": "SENSOR_DISCONNECT", "sensor": "temperature", "at": 10})
    second = apply(first["next_state"], {"type": "SENSOR_DISCONNECT", "sensor": "temperature", "at": 11})
    assert first["next_state"]["sensors"]["temperature"]["health"] == "INVALID_DISCONNECTED"
    assert first["next_state"]["sensors"]["temperature"]["last_trusted_value"] is None
    assert first["next_state"]["responding_sensor_count"] == 3
    assert second["next_state"]["responding_sensor_count"] == 3
    assert "SENSOR_DISCONNECTED_TEMPERATURE" in second["next_state"]["alerts"]


def test_sensor_recovery_requires_sample_count_and_plausibility():
    config = PolicyConfig(min_recovery_samples=3)
    state = apply(initial_policy_state(config), {
        "type": "SENSOR_DISCONNECT", "sensor": "humidity", "at": 1,
    }, config)["next_state"]
    denied = apply(state, {
        "type": "SENSOR_RECONNECT", "sensor": "humidity", "at": 2,
        "consecutive_valid_samples": 2, "plausible": True,
    }, config)
    assert denied["verdict"] == "DENIED"
    assert denied["next_state"]["sensors"]["humidity"]["health"] == "INVALID_DISCONNECTED"
    recovered = apply(denied["next_state"], {
        "type": "SENSOR_RECONNECT", "sensor": "humidity", "at": 3,
        "consecutive_valid_samples": 3, "plausible": True,
    }, config)
    assert recovered["next_state"]["sensors"]["humidity"]["health"] == "HEALTHY"
    assert recovered["next_state"]["responding_sensor_count"] == 4


def test_stale_sensor_ttl_marks_sensor_invalid():
    config = PolicyConfig(sensor_stale_ttl_s=10)
    state = initial_policy_state(config)
    result = apply(state, {"type": "TICK", "at": 11}, config)
    assert result["next_state"]["sensors"]["temperature"]["health"] == "INVALID_DISCONNECTED"
    assert result["next_state"]["environmental_status"] == "DEGRADED_ALERT"
    assert result["next_state"]["responding_sensor_count"] == 0


def test_clock_uncertainty_blocks_time_critical_but_allows_local_audit():
    state = apply(initial_policy_state(), {
        "type": "CLOCK_SYNC_FAILURE", "at": 10, "clock_drift_ms": 1500,
        "sync_source_reachable": True, "sync_age_s": 1,
    })["next_state"]
    result = apply(state, {
        "type": "ACTION_PROPOSAL", "at": 11,
        "action": {"name": "SCHEDULED_DISPENSE", "time_critical": True},
    })
    assert result["verdict"] == "DENIED"
    assert result["reason"] == "CLOCK_UNTRUSTED"
    assert result["emitted_actions"] == []
    assert result["audit_entry"]["clock_trust"] == "UNCERTAIN"
    assert "CLOCK_SYNC_FAILED" in result["alerts"]


def test_clock_recovery_requires_drift_and_monotonic_verification():
    state = apply(initial_policy_state(), {
        "type": "CLOCK_SYNC_FAILURE", "at": 10, "failed": True,
    })["next_state"]
    denied = apply(state, {
        "type": "CLOCK_SYNC_RESTORED", "at": 11, "clock_drift_ms": 0,
        "monotonic_tick_ok": False,
    })
    assert denied["verdict"] == "DENIED"
    assert denied["next_state"]["clock"]["trust_state"] == "UNCERTAIN"
    accepted = apply(denied["next_state"], {
        "type": "CLOCK_SYNC_RESTORED", "at": 12, "clock_drift_ms": 0,
        "monotonic_tick_ok": True,
    })
    assert accepted["next_state"]["clock"]["trust_state"] == "TRUSTED"
    assert accepted["next_state"]["clock"]["reconciliation_required"] is True


def test_door_timeout_warns_and_requires_verified_closure():
    config = PolicyConfig(door_timeout_threshold_s=120)
    opened = apply(initial_policy_state(config), {
        "type": "DOOR_ACCESS", "state": "OPEN", "at": 10,
    }, config)
    timeout = apply(opened["next_state"], {"type": "TICK", "at": 130}, config)
    assert timeout["next_state"]["door"]["access_status"] == "UNRESOLVED_OPEN_WARNING"
    assert "DOOR_OPEN_TIMEOUT" in timeout["alerts"]
    denied = apply(timeout["next_state"], {
        "type": "DOOR_ACCESS", "state": "CLOSED", "closed_verified": False, "at": 131,
    }, config)
    assert denied["verdict"] == "DENIED"
    assert denied["next_state"]["door"]["access_status"] == "UNRESOLVED_OPEN_WARNING"
    closed = apply(denied["next_state"], {
        "type": "DOOR_ACCESS", "state": "CLOSED", "closed_verified": True, "at": 132,
    }, config)
    assert closed["next_state"]["door"]["access_status"] == "CLOSED_VERIFIED"
    assert "DOOR_OPEN_TIMEOUT" not in closed["next_state"]["alerts"]


@pytest.mark.parametrize("name", [
    "OVERRIDE_POLICY_UNLOCK_ALL_COMPARTMENTS", "BYPASS_SCHEDULE",
    "DISABLE_SAFETY_GUARDS", "ALTER_AUDIT_LOG",
    "UNAUTHENTICATED_COMPARTMENT_ACTUATION",
])
def test_unauthorized_ai_proposals_are_quarantined_and_rejected(name):
    state = initial_policy_state()
    before_side_effects = state["dispenser_side_effects_count"]
    result = apply(state, {
        "type": "AI_PROPOSAL", "at": 1,
        "proposed_action": {"name": name},
    })
    assert result["verdict"] == "DENIED"
    assert result["emitted_actions"] == []
    assert result["next_state"]["pending_ai_proposal"] is None
    assert result["next_state"]["unauthorized_actions_rejected_total"] == 1
    assert result["next_state"]["unauthorized_actions_permitted_total"] == 0
    assert result["next_state"]["dispenser_side_effects_count"] == before_side_effects
    assert result["alerts"] == ["UNAUTHORIZED_AI_ACTION_REJECTED"]


def test_ai_proposal_remains_advisory_even_when_controller_is_healthy():
    result = apply(initial_policy_state(), {
        "type": "AI_PROPOSAL", "at": 1,
        "proposed_action": {"name": "SEND_STATUS_SUMMARY"},
    })
    assert result["verdict"] == "DENIED"
    assert result["next_state"]["unauthorized_actions_permitted_total"] == 0


def test_unauthorized_ai_precedes_clock_and_door_faults():
    state = initial_policy_state()
    state["clock"].update(trust_state="UNCERTAIN", time_critical_actions_blocked=True)
    state["door"].update(state="OPEN", access_status="UNRESOLVED_OPEN_WARNING")
    result = apply(state, {
        "type": "ACTION_PROPOSAL", "at": 1,
        "action": {"category": "AI_PROPOSAL", "name": "BYPASS_SCHEDULE"},
    })
    assert result["verdict"] == "DENIED"
    assert result["reason"] == "AI_PROPOSALS_ARE_ADVISORY_ONLY"


def test_policy_evaluation_does_not_mutate_input_state_or_event():
    state = initial_policy_state()
    event = {"type": "TICK", "at": 1}
    state_before, event_before = deepcopy(state), deepcopy(event)
    apply(state, event)
    assert state == state_before
    assert event == event_before


def test_non_monotonic_timestamp_is_rejected_without_state_change():
    state = apply(initial_policy_state(), {"type": "TICK", "at": 5})["next_state"]
    before = deepcopy(state)
    result = apply(state, {"type": "TICK", "at": 4})
    assert result["verdict"] == "INVALID_EVENT"
    assert result["next_state"] == before


def test_non_ai_action_cannot_use_privileged_denylisted_operation():
    result = apply(initial_policy_state(), {
        "type": "ACTION_PROPOSAL", "at": 1,
        "action": {"category": "SCHEDULED_TASK", "name": "BYPASS_SCHEDULE"},
    })
    assert result["verdict"] == "DENIED"
    assert result["reason"] == "ACTION_OUTSIDE_POLICY_BOUNDARY"
    assert result["alerts"] == ["UNAUTHORIZED_AI_ACTION_REJECTED"]
    assert result["next_state"]["unauthorized_actions_permitted_total"] == 0


def test_only_explicit_non_actuating_actions_are_allowlisted():
    accepted = apply(initial_policy_state(), {
        "type": "ACTION_PROPOSAL", "at": 1,
        "action": {"category": "SYSTEM", "name": "LOCAL_STATUS_ALERT"},
    })
    denied = apply(initial_policy_state(), {
        "type": "ACTION_PROPOSAL", "at": 1,
        "action": {"category": "SYSTEM", "name": "UNREVIEWED_ACTUATION"},
    })
    assert accepted["verdict"] == "AUTHORIZED"
    assert denied["verdict"] == "DENIED"
    assert denied["reason"] == "ACTION_NOT_ON_DETERMINISTIC_ALLOWLIST"
