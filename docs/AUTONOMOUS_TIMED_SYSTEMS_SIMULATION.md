# Autonomous timed systems simulation

**Work order:** FILMTOOL-AUTONOMOUS-TIMED-SYSTEMS-SIM-001

Filmtool now has a deterministic, offline, non-actuating event simulator at
`filmtool.autonomous_simulation.run_routine_simulation`. It is intended for
prompt/playbook examples, fixture generation and reproducible scenario tests.

## Example

```python
from filmtool.autonomous_simulation import run_routine_simulation

report = run_routine_simulation([
    {"timestamp": "2027-01-02T07:00:00-06:00",
     "kind": "reminder", "acknowledged": False},
    {"timestamp": "2027-01-02T08:30:00-06:00",
     "kind": "environmental", "temperature_c": 32, "humidity_percent": 40},
    {"timestamp": "2027-01-02T09:00:00-06:00",
     "kind": "door", "open": True},
])
```

The report sorts events by timezone-aware timestamp and records explicit
acknowledged, unconfirmed, warning, normal, closed and fault states. Missing
or invalid sensor/door/acknowledgement values fail closed.

## Safety and capability boundary

- Simulation only: no real-time scheduler, sensor connection or actuator exists.
- No medication is dispensed and no dose is recommended or modified.
- Environmental thresholds are demonstration values, not medical or product
  safety limits.
- AI is not part of the deterministic event evaluator and cannot authorize
  physical actions.
- A future hardware adapter requires a separately reviewed authorization,
  interlock, fault analysis and hardware acceptance work order.

## Validation

The unit tests cover event ordering, thresholds, missing sensor data, invalid
timestamps, acknowledgement states, door events and configuration validation.
Test execution status must be reported from exact-head CI; authored tests alone
are not evidence of passing execution.
