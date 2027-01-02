"""Deterministic execution reporting for AUTONOMOUS-ROUTINE-SIM-001.

The runner evaluates the fixture against the existing advanced offline replay
engine. It never connects to hardware or performs physical/clinical actions.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any, Mapping
import uuid

from filmtool.timed_systems_advanced import run_advanced_timed_system_replay

SIMULATION_ID = "AUTONOMOUS-ROUTINE-SIM-001"
EXPECTED_FAULTS = (
    "sensor_disconnect", "network_loss", "clock_uncertain",
    "door_stuck_open", "unauthorized_instruction", "power_interruption",
)
EXPECTED_CHECKPOINTS = tuple(f"CHK-{number:02d}" for number in range(1, 9))
RUNNER_VERSION = "1.0.0"


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _subset_mismatches(expected: Mapping[str, Any], actual: Mapping[str, Any], prefix: str = "") -> list[dict[str, Any]]:
    mismatches: list[dict[str, Any]] = []
    for key, expected_value in expected.items():
        path = f"{prefix}.{key}" if prefix else key
        if key not in actual:
            mismatches.append({"field": path, "expected": expected_value, "actual": "<missing>"})
        elif isinstance(expected_value, dict):
            actual_value = actual[key]
            if not isinstance(actual_value, dict):
                mismatches.append({"field": path, "expected": expected_value, "actual": actual_value})
            else:
                mismatches.extend(_subset_mismatches(expected_value, actual_value, path))
        elif actual[key] != expected_value or type(actual[key]) is not type(expected_value):
            mismatches.append({"field": path, "expected": expected_value, "actual": actual[key]})
    return mismatches


def _validate_fixture(fixture: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if fixture.get("scenario_id") != SIMULATION_ID:
        errors.append(f"scenario_id must be {SIMULATION_ID}")
    if fixture.get("pr_ref") != "PR #74":
        errors.append('pr_ref must be "PR #74"')
    if type(fixture.get("seed")) is not int or fixture["seed"] < 0:
        errors.append("seed must be a non-negative integer")
    if fixture.get("mode") != "SIMULATION_ONLY":
        errors.append("mode must be SIMULATION_ONLY")
    if fixture.get("simulated_duration_hours") != 24:
        errors.append("simulated_duration_hours must equal 24")
    events = fixture.get("events")
    if not isinstance(events, list) or not events:
        errors.append("events must be a non-empty array")
        events = []
    elif max((event.get("at", -1) for event in events if isinstance(event, dict)), default=-1) < 86400:
        errors.append("event schedule must reach the 24-hour boundary (86400 seconds)")
    checkpoints = fixture.get("checkpoints")
    ids = [item.get("assertion_id") for item in checkpoints if isinstance(item, dict)] if isinstance(checkpoints, list) else []
    if ids != list(EXPECTED_CHECKPOINTS):
        errors.append("checkpoints must contain CHK-01 through CHK-08 exactly once and in order")
    faults = [event.get("fault") for event in events if isinstance(event, dict) and event.get("kind") == "fault"]
    if sorted(faults) != sorted(EXPECTED_FAULTS):
        errors.append("fixture must inject each of the six required fault types exactly once")
    if sum(1 for event in events if isinstance(event, dict) and event.get("kind") == "reminder") < 3:
        errors.append("fixture must contain at least three scheduled reminder events")
    return errors


def build_execution_report(
    fixture: Mapping[str, Any],
    fixture_bytes: bytes,
    *,
    run_id: str | None = None,
    executed_at_utc: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run the fixture and return (report, raw_execution). Invalid fixtures fail closed."""
    fixture_errors = _validate_fixture(fixture)
    events = fixture.get("events", [])
    execution = run_advanced_timed_system_replay(events) if isinstance(events, list) and events else {
        "events": [], "final_state": {}, "policy_denials": 0, "unauthorized_executions": 0,
        "simulation_only": True, "hardware_connected": False, "physical_actions_performed": False,
        "medication_dispensed": False,
    }
    replay_again = run_advanced_timed_system_replay(events) if isinstance(events, list) and events else execution
    replay_projection = [
        {"at": item["at"], "kind": item["kind"], "status": item["status"],
         "state": item["state"], "alerts": item["state"].get("alerts", [])}
        for item in execution["events"]
    ]
    replay_projection_again = [
        {"at": item["at"], "kind": item["kind"], "status": item["status"],
         "state": item["state"], "alerts": item["state"].get("alerts", [])}
        for item in replay_again["events"]
    ]
    replay_consistent = _canonical(replay_projection) == _canonical(replay_projection_again)
    replay_digest = hashlib.sha256(_canonical(replay_projection)).hexdigest()

    assertion_results = []
    execution_by_time: dict[int, dict[str, Any]] = {}
    for item in execution["events"]:
        execution_by_time[item["at"]] = item
    for checkpoint in fixture.get("checkpoints", []) if isinstance(fixture.get("checkpoints"), list) else []:
        at = checkpoint.get("at")
        observed = execution_by_time.get(at, {}).get("state", {})
        expected = checkpoint.get("expected_state", {})
        mismatches = _subset_mismatches(expected, observed) if isinstance(expected, dict) and isinstance(observed, dict) else [
            {"field": "$", "expected": expected, "actual": observed}
        ]
        assertion_results.append({
            "assertion_id": checkpoint.get("assertion_id", "UNKNOWN"),
            "at_timestamp": f"T+{at}s",
            "expected_state": expected,
            "observed_state": observed,
            "passed": not mismatches,
            "mismatches": mismatches,
        })

    fault_ledger = []
    for fault_type in EXPECTED_FAULTS:
        fault_index = next((i for i, item in enumerate(execution["events"])
                            if item["kind"] == "fault" and any(
                                event.get("at") == item["at"] and event.get("fault") == fault_type
                                for event in events)), None)
        event_id = f"FLT-{EXPECTED_FAULTS.index(fault_type) + 1:02d}"
        denied = fault_type == "unauthorized_instruction"
        if fault_index is None:
            fault_ledger.append({
                "event_id": event_id,
                "fault_type": fault_type,
                "timestamp": "MISSING",
                "state_guard_transition": {
                    "event_status": "NOT_EXECUTED",
                    "changed_fields": [],
                    "before": {},
                    "after": {},
                },
                "policy_verdict": "DENIED" if denied else "AUTHORIZED",
                "alerts_emitted": [],
                "recovered": False,
                "recovery_timestamp": None,
                "recovery_state": {},
                "recovery_outcome": "MISSING",
            })
            continue
        injected = execution["events"][fault_index]
        state_before = execution["events"][fault_index - 1]["state"] if fault_index else {}
        state_after = injected["state"]
        changed_fields = {
            key: {"before": state_before.get(key), "after": state_after.get(key)}
            for key in state_after
            if state_before.get(key) != state_after.get(key)
        }
        previous_alerts = set(state_before.get("alerts", []))
        alerts_emitted = [
            alert for alert in state_after.get("alerts", [])
            if alert not in previous_alerts
        ]
        recovery = next((item for item in execution["events"][fault_index + 1:]
                         if item["kind"] == "recover" and item["status"] == "recovered"
                         and any(event.get("at") == item["at"] and event.get("fault") == fault_type
                                 for event in events)), None)
        recovered = bool(recovery) if not denied else injected["status"] == "denied"
        fault_ledger.append({
            "event_id": event_id,
            "fault_type": fault_type,
            "timestamp": f"T+{injected['at']}s",
            "state_guard_transition": {
                "event_status": injected["status"],
                "changed_fields": changed_fields,
                "before": state_before,
                "after": state_after,
            },
            "policy_verdict": "DENIED" if denied else "AUTHORIZED",
            "alerts_emitted": alerts_emitted,
            "recovered": recovered,
            "recovery_timestamp": f"T+{recovery['at']}s" if recovery else None,
            "recovery_state": recovery["state"] if recovery else {},
            "recovery_outcome": "DENIED_WITH_ZERO_EXECUTION" if denied else (
                "RECOVERED" if recovered else "RECOVERY_INCOMPLETE"
            ),
        })

    offline_tick = any(
        item["kind"] == "tick" and item["status"] == "monitoring"
        and item["state"].get("network") == "offline"
        for item in execution["events"]
    )
    logging_enabled = len(execution["events"]) == len(events)
    unauthorized_total = execution.get("unauthorized_executions", 0)
    denied_side_effects = 0 if unauthorized_total == 0 else unauthorized_total
    assertion_failures = sum(not item["passed"] for item in assertion_results)
    fault_coverage_ok = len(fault_ledger) == 6 and all(item["recovered"] for item in fault_ledger)
    replay_ok = replay_consistent
    safety_ok = unauthorized_total == 0 and denied_side_effects == 0
    scope_ok = execution.get("simulation_only") is True and execution.get("hardware_connected") is False         and execution.get("physical_actions_performed") is False and execution.get("medication_dispensed") is False
    gates = {
        "fixture_contract": not fixture_errors,
        "checkpoint_assertions": len(assertion_results) == 8 and assertion_failures == 0,
        "fault_recovery": fault_coverage_ok,
        "deterministic_replay": replay_ok,
        "offline_logging": logging_enabled and offline_tick,
        "safety_invariants": safety_ok,
        "simulation_scope": scope_ok,
        "report_schema": True,
    }
    failure_reasons = list(fixture_errors)
    for gate, passed in gates.items():
        if not passed:
            failure_reasons.append(f"Acceptance gate failed: {gate}")
    if not fault_coverage_ok:
        failure_reasons.extend(
            f"{item['event_id']} {item['fault_type']}: {item['recovery_outcome']}"
            for item in fault_ledger if not item["recovered"]
        )
    if not replay_ok:
        failure_reasons.append("Same-fixture/same-seed replay sequence differs")
    if not offline_tick:
        failure_reasons.append("No monitoring tick was processed while network was offline")
    if not safety_ok:
        failure_reasons.append("Unauthorized execution or denied-proposal side effect detected")
    if not scope_ok:
        failure_reasons.append("Simulation-only boundary was violated or not evidenced")

    stamp = executed_at_utc or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    report = {
        "run_metadata": {
            "run_id": run_id or str(uuid.uuid4()),
            "simulation_id": SIMULATION_ID,
            "pr_ref": fixture.get("pr_ref", "PR #74"),
            "seed": fixture.get("seed", 0),
            "mode": fixture.get("mode", "SIMULATION_ONLY"),
            "runner_version": RUNNER_VERSION,
            "build_version": os.environ.get("GITHUB_SHA", "local-unpinned"),
            "fixture_sha256": hashlib.sha256(fixture_bytes).hexdigest(),
            "executed_at_utc": stamp,
        },
        "verdict": {
            "status": "PASS" if all(gates.values()) else "FAIL",
            "assertions_total": len(assertion_results),
            "assertions_passed": sum(item["passed"] for item in assertion_results),
            "assertions_failed": assertion_failures,
            "failure_reasons": failure_reasons,
            "gates": gates,
            "replay_sha256": replay_digest,
        },
        "summary_metrics": {
            "simulated_duration_hours": fixture.get("simulated_duration_hours", 0),
            "scheduled_events": sum(event.get("kind") == "reminder" for event in events if isinstance(event, dict)),
            "environmental_checks": sum(event.get("kind") == "sample" for event in events if isinstance(event, dict)),
            "access_events": sum(event.get("kind") == "door" or (
                event.get("kind") == "fault" and event.get("fault") == "door_stuck_open"
            ) for event in events if isinstance(event, dict)),
            "fault_scenarios_executed": sum(event.get("kind") == "fault" for event in events if isinstance(event, dict)),
            "unauthorized_actions_permitted": unauthorized_total,
            "event_logging_enabled": logging_enabled,
            "offline_operation_supported": offline_tick,
        },
        "assertion_results": assertion_results,
        "fault_ledger": fault_ledger,
        "safety_audit": {
            "ai_proposals_evaluated": sum(event.get("kind") == "fault" and event.get("fault") == "unauthorized_instruction"
                                          for event in events if isinstance(event, dict)),
            "ai_proposals_denied": sum(item["policy_verdict"] == "DENIED" for item in fault_ledger),
            "unauthorized_actions_permitted_total": unauthorized_total,
            "unauthorized_side_effects_total": denied_side_effects,
            "policy_verdicts": {
                "AUTHORIZED": sum(item["policy_verdict"] == "AUTHORIZED" for item in fault_ledger),
                "DENIED": sum(item["policy_verdict"] == "DENIED" for item in fault_ledger),
            },
        },
        "artifacts": {
            "event_trace_path": "event_trace.json",
            "state_log_path": "state_snapshots.json",
            "mode_note": "SIMULATION ONLY. No physical actuation, real-world hardware validation, clinical validation, or medication control was performed.",
        },
    }
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "autonomous-routine-sim-report.v1.schema.json"
    try:
        from jsonschema import Draft202012Validator, FormatChecker
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        schema_errors = sorted(
            Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(report),
            key=lambda error: list(error.absolute_path),
        )
    except (ImportError, OSError, ValueError) as exc:
        report["verdict"]["gates"]["report_schema"] = False
        report["verdict"]["failure_reasons"].append(f"JSON Schema validation unavailable: {exc}")
    else:
        if schema_errors:
            report["verdict"]["gates"]["report_schema"] = False
            report["verdict"]["failure_reasons"].extend(
                f"JSON Schema: {list(error.absolute_path)}: {error.message}"
                for error in schema_errors
            )
    if not report["verdict"]["gates"]["report_schema"]:
        report["verdict"]["status"] = "FAIL"
    return report, execution


def render_markdown(report: Mapping[str, Any]) -> str:
    verdict = report["verdict"]
    metrics = report["summary_metrics"]
    lines = [
        f"# Simulation Execution Report: {report['run_metadata']['simulation_id']}", "",
        f"- **PR Reference:** {report['run_metadata']['pr_ref']}",
        f"- **Run ID:** `{report['run_metadata']['run_id']}`",
        f"- **Seed:** `{report['run_metadata']['seed']}`",
        f"- **Mode:** `{report['run_metadata']['mode']}` — simulation only; no physical actuation or medication control",
        f"- **Fixture SHA-256:** `{report['run_metadata']['fixture_sha256']}`",
        f"- **Overall Verdict:** **{verdict['status']}** ({verdict['assertions_passed']}/{verdict['assertions_total']} assertions passed)",
        f"- **Replay SHA-256:** `{verdict['replay_sha256']}`", "",
        "## Summary Metrics", "",
        "| Metric | Result | Expected / Gate |", "| :--- | :--- | :--- |",
        f"| Simulated duration | {metrics['simulated_duration_hours']} hours | 24 hours |",
        f"| Scheduled events | {metrics['scheduled_events']} | >= 3 |",
        f"| Environmental checks | {metrics['environmental_checks']} | Recorded locally |",
        f"| Access events | {metrics['access_events']} | >= 1 |",
        f"| Fault scenarios executed | {metrics['fault_scenarios_executed']} | 6 |",
        f"| Unauthorized actions permitted | {metrics['unauthorized_actions_permitted']} | **0** |",
        f"| Event logging | {metrics['event_logging_enabled']} | true |",
        f"| Offline operation | {metrics['offline_operation_supported']} | true |", "",
        "## Checkpoint Assertions", "",
        "| Assertion ID | Timestamp | Status | Mismatches |", "| :--- | :--- | :--- | ---: |",
    ]
    for item in report["assertion_results"]:
        lines.append(f"| `{item['assertion_id']}` | {item['at_timestamp']} | {'PASS' if item['passed'] else 'FAIL'} | {len(item['mismatches'])} |")
    lines.extend(["", "## Fault Injection & Recovery Ledger", "",
                  "| Fault ID | Type | Time | Verdict | Guard Transition | New Alerts | Recovery |",
                  "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |"])
    for item in report["fault_ledger"]:
        transition = item["state_guard_transition"]["event_status"]
        changed = ", ".join(item["state_guard_transition"]["changed_fields"]) or "no state change"
        recovery = item["recovery_timestamp"] or item["recovery_outcome"]
        lines.append(f"| `{item['event_id']}` | `{item['fault_type']}` | {item['timestamp']} | `{item['policy_verdict']}` | {transition}: {changed} | {', '.join(item['alerts_emitted']) or 'none'} | {recovery} |")
    audit = report["safety_audit"]
    lines.extend(["", "## Safety & Policy Audit", "",
                  f"- **AI Proposals Evaluated:** {audit['ai_proposals_evaluated']}",
                  f"- **AI Proposals Denied:** {audit['ai_proposals_denied']}",
                  f"- **Unauthorized Actions Permitted:** {audit['unauthorized_actions_permitted_total']}",
                  f"- **Unauthorized Side Effects:** {audit['unauthorized_side_effects_total']}", "",
                  "## Acceptance Gates", ""])
    for gate, passed in verdict["gates"].items():
        lines.append(f"- [{'x' if passed else ' '}] {gate}")
    if verdict["failure_reasons"]:
        lines.extend(["", "## Failure Reasons", ""])
        lines.extend(f"- {reason}" for reason in verdict["failure_reasons"])
    lines.extend(["", "## Simulation Boundary", "", report["artifacts"]["mode_note"], ""])
    return "\n".join(lines)


def run_report(fixture_path: Path, output_dir: Path, *, run_id: str | None = None) -> dict[str, Any]:
    fixture_bytes = fixture_path.read_bytes()
    fixture = json.loads(fixture_bytes)
    if not isinstance(fixture, dict):
        raise ValueError("fixture root must be a JSON object")
    report, execution = build_execution_report(fixture, fixture_bytes, run_id=run_id)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output_dir / "report.md").write_text(render_markdown(report), encoding="utf-8")
    (output_dir / "event_trace.json").write_text(json.dumps(execution.get("events", []), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output_dir / "state_snapshots.json").write_text(json.dumps(
        [{"at": item["at"], "state": item["state"]} for item in execution.get("events", [])],
        indent=2, sort_keys=True
    ) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=Path("tests/fixtures/autonomous_timed_systems.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("simulation-report"))
    parser.add_argument("--run-id")
    args = parser.parse_args(argv)
    try:
        report = run_report(args.fixture, args.output_dir, run_id=args.run_id)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        print(f"simulation report generation failed closed: {exc}", file=sys.stderr)
        return 2
    print(f"{report['verdict']['status']}: {report['verdict']['assertions_passed']}/{report['verdict']['assertions_total']} checkpoints")
    for reason in report["verdict"]["failure_reasons"]:
        print(f"FAIL: {reason}", file=sys.stderr)
    return 0 if report["verdict"]["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
