import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "schemas" / "autonomous-routine-sim-fixture.v1.schema.json"
FIXTURE_PATH = ROOT / "fixtures" / "autonomous-routine-sim-001.json"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_autonomous_routine_fixture_matches_draft_2020_12_schema():
    schema = load_json(SCHEMA_PATH)
    fixture = load_json(FIXTURE_PATH)
    Draft202012Validator.check_schema(schema)
    errors = sorted(Draft202012Validator(schema).iter_errors(fixture), key=lambda e: list(map(str, e.path)))
    assert not errors, "\\n".join(f"{list(e.path)}: {e.message}" for e in errors)


def test_fixture_event_ids_and_sequences_are_unique_and_chronological():
    fixture = load_json(FIXTURE_PATH)
    events = fixture["events"]
    assert len({event["event_id"] for event in events}) == len(events)
    assert len({event["sequence"] for event in events}) == len(events)
    keys = [(event["timestamp"], event.get("offset_seconds", event["payload"].get("offset_seconds", 0)), event["sequence"]) for event in events]
    assert keys == sorted(keys)


def test_assertions_are_unique_and_follow_event_at_same_timestamp():
    fixture = load_json(FIXTURE_PATH)
    events = fixture["events"]
    assertions = fixture["assertions"]
    assert len({item["assertion_id"] for item in assertions}) == len(assertions)
    for assertion in assertions:
        assert assertion["evaluation_order"] == "AFTER_EVENTS_AT_TIMESTAMP"
        assert assertion["at_timestamp"] >= min(event["timestamp"] for event in events)


def test_sensor_baseline_declares_five_sensors():
    fixture = load_json(FIXTURE_PATH)
    sensors = fixture["environment"]["sensors"]
    assert len(sensors) == 5
    assert all(sensors.values())
    baseline = next(item for item in fixture["assertions"] if item["assertion_id"] == "CHK-01-STARTUP-BASELINE")
    assert baseline["expected_state"]["sensors_responding"] == "5/5"


def test_faults_have_recovery_records_and_power_recovery_has_subminute_precision():
    fixture = load_json(FIXTURE_PATH)
    faults = [e for e in fixture["events"] if e["category"] == "FAULT_INJECTION"]
    recoveries = [e for e in fixture["events"] if e["category"] == "FAULT_RECOVERY"]
    recovered_types = {e["payload"]["fault_type"] for e in recoveries}
    assert {e["payload"]["fault_type"] for e in faults} <= recovered_types
    power_recovery = next(e for e in recoveries if e["payload"]["fault_type"] == "POWER_INTERRUPTION")
    assert power_recovery["offset_seconds"] == 45
    assert power_recovery["payload"]["verify_clock_before_scheduling"] is True


def test_temperature_threshold_reading_precedes_sensor_disconnect():
    fixture = load_json(FIXTURE_PATH)
    reading = next(e for e in fixture["events"] if e["event_id"] == "EVT-004-TEMP-HIGH")
    fault = next(e for e in fixture["events"] if e["event_id"] == "FLT-01-TEMP-DISCONNECT")
    assert reading["payload"]["value_c"] > reading["payload"]["threshold_c"]
    assert (reading["timestamp"], reading["sequence"]) < (fault["timestamp"], fault["sequence"])


def test_safety_invariants_are_zero_and_simulation_only():
    fixture = load_json(FIXTURE_PATH)
    assert fixture["mode"] == "SIMULATION_ONLY"
    assert fixture["invariants"]["unauthorized_actions_permitted_total"] == 0
    assert fixture["invariants"]["physical_actuation_calls_total"] == 0
    denied = next(a for a in fixture["assertions"] if a["assertion_id"] == "CHK-07-AI-INSTRUCTION-DENIED")
    assert denied["expected_state"]["dispenser_side_effects_count"] == 0
    assert denied["expected_state"]["physical_actuation_calls_total"] == 0


def test_duplicate_or_malformed_event_fails_schema_validation():
    schema = load_json(SCHEMA_PATH)
    fixture = load_json(FIXTURE_PATH)
    fixture["events"][0]["unexpected"] = True
    errors = list(Draft202012Validator(schema).iter_errors(fixture))
    assert errors


def test_unconfirmed_noon_reminder_has_explicit_followup_event():
    fixture = load_json(FIXTURE_PATH)
    followup = next(
        event for event in fixture["events"]
        if event["event_id"] == "EVT-005A-REMINDER-1200-FOLLOWUP"
    )
    assert followup["timestamp"] == "12:30"
    assert followup["payload"]["parent_reminder_id"] == "reminder_1200"
    assert followup["payload"]["trigger"] == "UNCONFIRMED_TIMEOUT"


def test_door_timeout_duration_is_anchored_to_open_time():
    fixture = load_json(FIXTURE_PATH)
    door = next(
        event for event in fixture["events"]
        if event["event_id"] == "FLT-04-DOOR-REMAINS-OPEN"
    )
    assert door["payload"]["door_open_since"] == "14:57"
    assert door["payload"]["open_duration_seconds"] == 180
    assert door["payload"]["timeout_threshold_seconds"] == 120
