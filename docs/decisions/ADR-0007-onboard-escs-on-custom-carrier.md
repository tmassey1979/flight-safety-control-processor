# ADR 0007: Onboard ESCs on the Custom Carrier

- **Status:** Accepted (owner decision, 2026-12-21)
- **Supersedes:** the original FSCP-S-005 ("no physical actuator output path")
- **Scope:** custom K26 carrier (ADR 0006) and the protected output-authority boundary

## Context

The project owner wants the custom carrier to integrate the ESCs, the IMUs and other sensors, and power
management on one board. The original requirement FSCP-S-005 excluded any physical actuator path in the
prototype phase.

## Decision

1. Onboard ESCs are in scope for the custom carrier.
2. ESC command outputs are driven **only** from the protected output-authority boundary, which accepts
   only governor ACCEPT/CONSTRAIN decisions (revised FSCP-S-005). Operator input, AXI register writes,
   and debug paths have no direct route to them. That keeps FSCP-SYS-003, F-001 and F-009 intact.
3. Hardware enforces a motors-off safe state on reset, an unconfigured FPGA, a supervisor fault, stale
   authority, or loss of the boundary's refresh (new FSCP-S-008).
4. ESC power needs a hardware arming interlock and an emergency power cut that do not depend on the FPGA
   or software (new FSCP-S-009).
5. Actuator bench tests follow a documented procedure with props removed, a current-limited supply and a
   physical kill switch (new FSCP-S-010).

## Consequences

- The mock output boundary becomes the gate for a real output stage. The output stage RTL (for example an
  ESC protocol encoder) must take its input only from the boundary's recorded decisions plus an
  independently specified command source that the governor has authorized. No control laws are added by
  this ADR.
- The PL pin plan generator still rejects ESC/motor signal names until the carrier design defines the
  ESC interface and its safe-state hardware. ESC pins will then be added as a separate, reviewed
  "output authority" group.
- Hazard analysis (roadmap Phase 5) becomes more urgent, because physical outputs now exist.
- Nothing in this repository is flight-certified. Passenger-carrying use remains out of scope until
  independent safety assessment.
