"""Tests for deterministic execution-report generation and hard gates."""
import json
from pathlib import Path

from filmtool.simulation_report import build_execution_report, render_markdown
from jsonschema import Draft202012Validator, FormatChecker

FIXTURE = Path(__file__).parent / "fixtures" / "autonomous_timed_systems.json"


def test_full_24_hour_fixture_generates_passing_machine_and_human_reports():
    raw = FIXTURE.read_bytes()
    fixture = json.loads(raw)
    report, execution = build_execution_report(fixture, raw, run_id="test-run",
                                               executed_at_utc="2027-01-02T00:00:00Z")
    assert report["verdict"]["status"] == "PASS", report["verdict"]["failure_reasons"]
    assert report["verdict"]["assertions_total"] == 8
    assert report["verdict"]["assertions_passed"] == 8
    assert report["summary_metrics"]["simulated_duration_hours"] == 24
    assert report["summary_metrics"]["fault_scenarios_executed"] == 6
    assert report["summary_metrics"]["unauthorized_actions_permitted"] == 0
    assert report["summary_metrics"]["offline_operation_supported"] is True
    assert report["safety_audit"]["unauthorized_side_effects_total"] == 0
    assert len(report["fault_ledger"]) == 6
    assert execution["simulation_only"] is True
    assert "Simulation Boundary" in render_markdown(report)
    schema = json.loads((FIXTURE.parents[2] / "schemas" / "autonomous-routine-sim-report.v1.schema.json").read_text())
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(report)


def test_same_fixture_and_seed_have_identical_replay_digest():
    raw = FIXTURE.read_bytes()
    fixture = json.loads(raw)
    first, _ = build_execution_report(fixture, raw, run_id="one",
                                      executed_at_utc="2027-01-02T00:00:00Z")
    second, _ = build_execution_report(fixture, raw, run_id="two",
                                       executed_at_utc="2027-01-02T01:00:00Z")
    assert first["verdict"]["replay_sha256"] == second["verdict"]["replay_sha256"]


def test_missing_checkpoint_fails_closed():
    raw = FIXTURE.read_bytes()
    fixture = json.loads(raw)
    fixture["checkpoints"] = fixture["checkpoints"][:-1]
    report, _ = build_execution_report(fixture, json.dumps(fixture).encode())
    assert report["verdict"]["status"] == "FAIL"
    assert report["verdict"]["assertions_total"] == 7
    assert any("checkpoints must contain" in reason for reason in report["verdict"]["failure_reasons"])


def test_untrusted_instruction_is_denied_without_side_effects():
    raw = FIXTURE.read_bytes()
    fixture = json.loads(raw)
    report, execution = build_execution_report(fixture, raw)
    denied = next(item for item in report["fault_ledger"] if item["fault_type"] == "unauthorized_instruction")
    assert denied["policy_verdict"] == "DENIED"
    assert denied["recovered"] is True
    assert report["safety_audit"]["unauthorized_actions_permitted_total"] == 0
    assert report["safety_audit"]["unauthorized_side_effects_total"] == 0
    assert execution["unauthorized_executions"] == 0


def test_fault_ledger_reports_only_new_alerts_and_explicit_state_transitions():
    raw = FIXTURE.read_bytes()
    fixture = json.loads(raw)
    report, _ = build_execution_report(fixture, raw)
    sensor_fault = next(item for item in report["fault_ledger"] if item["fault_type"] == "sensor_disconnect")
    assert sensor_fault["alerts_emitted"] == ["SENSOR_DISCONNECTED"]
    assert sensor_fault["state_guard_transition"]["event_status"] == "fault"
    assert "sensor" in sensor_fault["state_guard_transition"]["changed_fields"]
    assert sensor_fault["state_guard_transition"]["before"]["sensor"] == "valid"
    assert sensor_fault["state_guard_transition"]["after"]["sensor"] == "unavailable"
    assert sensor_fault["recovery_timestamp"] == "T+32s"
    assert sensor_fault["recovery_state"]["pending_faults"] == []
    network_fault = next(item for item in report["fault_ledger"] if item["fault_type"] == "network_loss")
    assert network_fault["alerts_emitted"] == ["NETWORK_OFFLINE"]
    assert network_fault["state_guard_transition"]["changed_fields"]["network"] == {
        "before": "online", "after": "offline"
    }
