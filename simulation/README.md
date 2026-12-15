# Offline Simulation

The first milestone is an offline architecture model, not a flight dynamics controller.

## Scope

Model timestamped sensor-message envelopes and validity metadata; abstract state-estimate validity/confidence; operator intent requests; safety-governor decision categories (accept, constrain, reject, degraded response); independent supervisor observations; mock output authorization/rejection; deterministic event ordering, data age, deadlines, and injected faults.

## Exclusions

- No real sensor drivers.
- No flight dynamics model intended to validate aircraft behavior.
- No control laws, control gains, motor allocation, ESC protocol, or actuator commands.
- No hardware-in-the-loop or physical output connection.
- No use for flight or certification evidence.

## First deliverables

1. Typed message contracts with explicit validity and timestamps.
2. Deterministic event scheduler/test harness.
3. Abstract governor decision model with documented assumptions.
4. Fault injection for stale, missing, conflicting, invalid inputs, and deadline misses.
5. Tests proving invalid or unauthorized requests cannot cross the mock output boundary.
6. Reproducible timing and test reports.

The simulator checks software and architecture properties; it cannot establish that a real aircraft or safety envelope is safe.
