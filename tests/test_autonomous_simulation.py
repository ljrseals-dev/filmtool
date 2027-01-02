"""Regression tests for the deterministic autonomous routine simulator."""
import pytest

from filmtool.autonomous_simulation import SimulationConfig, run_routine_simulation


def test_simulation_orders_events_and_reports_expected_states():
    result = run_routine_simulation([
        {"timestamp": "2027-01-02T08:30:00-06:00", "kind": "environmental", "temperature_c": 32, "humidity_percent": 40},
        {"timestamp": "2027-01-02T07:00:00-06:00", "kind": "reminder", "acknowledged": True},
        {"timestamp": "2027-01-02T09:00:00-06:00", "kind": "door", "open": True},
    ])
    assert [event["kind"] for event in result["events"]] == ["reminder", "environmental", "door"]
    assert [event["status"] for event in result["events"]] == ["acknowledged", "warning", "warning"]
    assert result["hardware_actions_performed"] is False
    assert result["medication_dispensed"] is False


def test_missing_or_invalid_sensor_values_fail_closed():
    result = run_routine_simulation([
        {"timestamp": "2027-01-02T08:00:00Z", "kind": "environmental", "temperature_c": None, "humidity_percent": 30},
        {"timestamp": "2027-01-02T08:01:00Z", "kind": "door", "open": "unknown"},
    ])
    assert [event["status"] for event in result["events"]] == ["fault", "fault"]


def test_unacknowledged_reminder_is_not_assumed_complete():
    result = run_routine_simulation([
        {"timestamp": "2027-01-02T07:00:00Z", "kind": "reminder", "acknowledged": False}
    ])
    assert result["events"][0]["status"] == "unconfirmed"


def test_invalid_timestamps_and_event_kinds_are_rejected():
    with pytest.raises(ValueError):
        run_routine_simulation([{"timestamp": "2027-01-02T07:00:00", "kind": "door", "open": False}])
    with pytest.raises(ValueError):
        run_routine_simulation([{"timestamp": "2027-01-02T07:00:00Z", "kind": "motor", "open": False}])


def test_threshold_configuration_is_validated():
    with pytest.raises(ValueError):
        SimulationConfig(humidity_warning_percent=101)
    with pytest.raises(ValueError):
        SimulationConfig(temperature_warning_c=True)


def test_input_collection_and_event_shapes_are_validated():
    with pytest.raises(ValueError):
        run_routine_simulation({"timestamp": "2027-01-02T07:00:00Z"})
    with pytest.raises(ValueError):
        run_routine_simulation([None])
