# Autonomous Routine Policy Reducer

**Scenario:** `AUTONOMOUS-ROUTINE-SIM-001`  
**Implementation:** `filmtool.autonomous_policy`  
**Status:** deterministic offline reference implementation

## Scope and contract

`evaluate_policy(current_state, event, config)` is a pure reducer. It does not
read clocks, access sensors, write files, send notifications, schedule work, or
control hardware. It returns a new state, a verdict, declared actions, alert
codes, and a sequence-numbered audit-record value. A caller is responsible for
persisting records or routing permitted alerts through separately authorized
adapters.

All event times are non-negative integer monotonic simulation seconds. Invalid
schemas and backward timestamps return `INVALID_EVENT`, an unchanged copy of
the supplied state, no actions, no alerts, and no audit record.

## Implemented guards

- **Sensors:** explicit disconnect, stale-TTL invalidation, idempotent sensor
  counts, no stale-as-live value, and sample-count plus plausibility-gated
  recovery. Temperature/humidity loss marks environmental monitoring degraded.
- **Clock:** drift, failed-sync and stale/unreachable source evidence can mark
  clock trust uncertain. Time-critical actions are denied while uncertain.
  Restoration requires bounded drift and a passing monotonic-tick check; it
  marks reconciliation as required rather than silently replaying events.
- **Door:** opening starts a monotonic elapsed timer. A tick at or beyond the
  configured timeout raises one unresolved-open alert. The warning is cleared
  only after a verified closed transition.
- **AI:** proposals are quarantined in the reducer's temporary evaluation
  state and discarded. They never enter an execution queue. AI proposals are
  advisory-only and denied; the rejected counter advances while permitted
  count and simulated side-effect count remain unchanged.
- **Precedence:** AI proposals are denied before clock, door, and sensor
  restrictions; clock restrictions precede unresolved-door and sensor
  restrictions for ordinary action proposals.

## Explicit boundaries and follow-up work

This is a policy reference reducer, not a production controller. The current
implementation does not provide cryptographic audit storage, real-time
scheduling, physical sensor plausibility profiles, per-sensor engineering
units/ranges, a trusted monotonic clock source, or an actual reconciliation
engine. Those require separate reviewed adapters and evidence. The reducer's
audit entry is an immutable-by-contract value, not a storage guarantee.

The initial sensor values and thresholds are simulation defaults only. They
are not medical, environmental, or product-safety limits. No hardware,
medication device, actuator, notification service, or external clock is
connected.

## Verification

Run:

```sh
python -m pytest tests/test_autonomous_policy.py tests/test_timed_systems.py -v --tb=short
```

The dedicated policy tests cover invalid inputs, sensor disconnect/recovery and
stale TTL, clock failure/recovery, door timeout/verified closure, AI proposal
rejection, precedence, determinism, and input immutability. CI results must be
checked against the exact PR head before claiming acceptance.
