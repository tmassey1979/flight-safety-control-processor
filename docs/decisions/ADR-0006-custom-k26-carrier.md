# ADR 0006: Custom K26 Carrier and PL I/O Allocation Rules

- **Status:** Accepted (carrier approach), Proposed (pin plan)
- **Date:** 2026-12-21
- **Scope:** K26 prototype carrier and programmable-logic I/O

## Context

ADR 0001 left the carrier board open. KV260/KR260 starter kits fix their connector sets and do not provide
the redundant sensor channels, external supervisor lines or isolation that FSCP's interface architecture
calls for.

## Decision

1. Use a **custom carrier** for the K26 SOM (owner decision).
2. Allocate PL I/O by rule, from logical ports, with a generator that enforces the rules
   (`hw/scripts/gen_k26_io_plan.py`):
   - redundant A/B channels on different HD banks (43 vs 44);
   - timing-capture inputs on global-clock-capable pins;
   - 3.3 V signals only on HD banks;
   - no actuator/motor-command signals (FSCP-S-005);
   - status lines that fail safe to "faulted" through carrier pull-downs (FSCP-S-001).
3. Add off-SOM supervision lines (heartbeat, fault, watchdog-OK) so an external watchdog can observe
   FSCP independently of the SOM's clock and supply (FSCP-S-002, FSCP-S-007).

## Consequences

- Carrier design must follow AMD UG1091 and provide 3.3 V VCCO on banks 43 to 45.
- Bank separation reduces, but does not remove, common-cause failure between A and B channels. Both
  share one SOM.
- HP banks and GTH lanes stay reserved until perception sensors are chosen.
- The pin plan is not Vivado-checked yet. Run the I/O DRC before layout.

## Revisit when

Sensor part numbers, camera/LiDAR/radar interfaces, or the safety analysis's independence requirements
are decided.
