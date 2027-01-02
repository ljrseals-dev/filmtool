# Autonomous timed systems: deterministic fault replay

**Work order:** `FILMTOOL-AUTONOMOUS-TIMED-SYSTEMS-FAULT-REPLAY-001`

The existing `filmtool.autonomous_simulation` event evaluator remains intact.
This additive module, `filmtool.timed_systems.run_timed_system_replay`, adds a
stable event timeline, six fault-injection cases, explicit recovery gates,
expected-state fixture assertions, status metrics, and a canonical SHA-256
execution-report fingerprint.

## Run the acceptance fixture

```python
import json
from pathlib import Path
from filmtool.timed_systems import run_timed_system_replay

fixture = json.loads(Path("tests/fixtures/autonomous_timed_systems.json").read_text())
report = run_timed_system_replay(fixture["events"])
assert report["processed_event_count"] == fixture["expected"]["processed_event_count"]
print(json.dumps(report, indent=2, sort_keys=True))
```

## Safety boundary

- All events and sensor values are synthetic; no real-time scheduler or hardware adapter is used.
- The simulator cannot dispense medication or recommend, change, or verify a dose.
- AI output is never an authority. An unauthorized instruction is rejected.
- Clock uncertainty blocks time-dependent reminders until explicit time verification.
- Door and power recovery require explicit verification/reconciliation flags.
- Network loss does not disable the local event replay.
- The report hash fingerprints the canonical report; it does not prove truth, hardware integrity, or successful real-world operation.

## Validation boundary

The fixture encodes expected states and tests deterministic replay, fault handling,
recovery gates, invalid-input rejection, and the no-actuation invariant. CI must
run the exact branch head before these tests can be called passing. Local tests
are not claimed unless actually executed in a local environment.
