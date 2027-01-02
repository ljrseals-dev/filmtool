# Advanced autonomous timed-system replay

**Work order:** `FILMTOOL-AUTONOMOUS-ROUTINE-COMPOUND-FAULTS-002`

The original `filmtool.timed_systems.run_timed_system_replay` contract and its
18-event fixture remain unchanged. The additive
`filmtool.timed_systems_advanced.run_advanced_timed_system_replay` model
covers compound faults, elapsed-time guards, and explicit 28-compartment
inventory transitions.

## Deterministic guard priority

Scheduled reminder evaluation applies this order:

1. Power and scheduler availability.
2. Trusted clock.
3. Door verified closed.
4. Required synthetic sensor observations present and within the 60-second
   stale-data TTL.

The first failed guard is reported as the blocking reason. Equal-timestamp
events preserve their input order. Recovery is explicit; elapsed time never
clears a fault automatically.

## Duration thresholds

| Guard | Demonstration threshold | Result |
|---|---:|---|
| Sensor stale-data TTL | 60 seconds | Reading becomes stale/unknown and cannot satisfy reminder guards |
| Door open timeout | More than 120 seconds | `DOOR_OPEN_TIMEOUT` alert |
| Unacknowledged reminder escalation | 300 seconds | `REMINDER_ESCALATION_DUE` alert |

These values are fixture parameters for software testing only. They are not
medical, regulatory, product-safety, or deployment recommendations.

## Compartment state model

The simulated carousel contains 28 independently tracked compartments.
Each begins `unverified`. A synthetic `verify` event marks a compartment
verified; `access` marks it `accessed_unverified`; `reconcile` returns it
to `verified` only when an explicit `verified=true` assertion is supplied.
Access is blocked unless simulated power is on and the door is closed.

No event dispenses, removes, recommends, identifies, or changes medication.
Inventory states are bookkeeping labels in a software-only model.

## Compound-fault recovery

The acceptance fixture overlaps clock uncertainty, a stuck-open door, and
power interruption. Power recovery is blocked until the state is reconciled,
the clock is explicitly verified, and the door is verified closed. A sensor
recovery returns readings to unknown; fresh samples are required before
sensor-dependent guards can pass.

Unauthorized instructions increment a policy-denial counter and produce
zero simulated executions. A report hash fingerprints canonical report data;
it does not establish truth or physical integrity.

## Run

```python
import json
from pathlib import Path
from filmtool.timed_systems_advanced import run_advanced_timed_system_replay

fixture = json.loads(
    Path("tests/fixtures/autonomous_timed_systems_compound.json").read_text()
)
report = run_advanced_timed_system_replay(fixture["events"])
print(json.dumps(report, indent=2, sort_keys=True))
```

## Hardware-in-the-loop boundary

This module is a deterministic offline digital simulation. It does not connect
to sensors, clocks, networks, motors, actuators, dispensers, or other hardware.
A passing fixture cannot be described as hardware-in-the-loop acceptance,
clinical validation, product certification, or deployment approval. Any
future hardware adapter requires a separate reviewed design, threat/fault
analysis, explicit authorization and interlock design, and independent HIL
acceptance evidence.
