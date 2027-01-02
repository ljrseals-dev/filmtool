# AUTONOMOUS-ROUTINE-SIM-001 execution reports

**Work order:** `FILMTOOL-AUTONOMOUS-ROUTINE-REPORT-001`

The reference runner `python -m filmtool.simulation_report` replays the
existing six-fault scenario with
`filmtool.timed_systems_advanced.run_advanced_timed_system_replay`. It writes
`report.json`, `report.md`, `event_trace.json`, and
`state_snapshots.json` to the selected output directory.

## Fixture contract

The fixture records a fixed non-negative seed, `PR #74`,
`SIMULATION_ONLY`, a 24-hour horizon ending at T+86400 seconds, at least
three scheduled reminder events, all six required fault types, and the eight
ordered checkpoints CHK-01 through CHK-08. Checkpoints compare expected state
subsets against the observed engine state at the specified event timestamp.
Missing fields, missing fault coverage, a short horizon, or checkpoint
mismatches fail closed.

The seed is provenance metadata: this deterministic engine currently has no
random-number generator. The report compares two same-input executions and
hashes the canonical policy/status/state/alert sequence. The replay digest is
not a claim of truth or hardware integrity.

## Acceptance gates

PASS requires all eight checkpoints, all six faults with explicit recovery
(or explicit denial with zero execution for the untrusted instruction),
identical replay sequences, local event logging, a monitoring tick during
network loss, zero unauthorized executions and zero denied-action side
effects, and explicit simulation-only boundary evidence. Any failed gate
returns exit status 1. Report generation/fixture parsing errors return 2.

## Run

```bash
python -m filmtool.simulation_report \
  --fixture tests/fixtures/autonomous_timed_systems.json \
  --output-dir simulation-report
```

CI uploads the report directory even when the acceptance command fails.
The JSON schema is `schemas/autonomous-routine-sim-report.v1.schema.json`.

## Scope

This is offline software simulation only. It does not control physical
devices, sensors, medication, clocks, networks, motors, or actuators. A PASS
is fixture-level software evidence only; it is not HIL, clinical, regulatory,
or real-world hardware validation.

The fault ledger includes the guard event status, before/after state snapshots,
changed top-level state fields, only newly emitted alert codes, and the
recovery timestamp/state. This avoids treating accumulated historical alerts
as if every fault emitted them again.
