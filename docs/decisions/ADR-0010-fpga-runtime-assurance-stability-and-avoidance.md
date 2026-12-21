# ADR 0010: FPGA Runtime Assurance for Stability and Obstacle Avoidance

- **Status:** Proposed (2026-12-21). Waiting on the owner's choice between: (A) FPGA safety net over ArduPilot (recommended), (B) FPGA filters commands but never flies, (C) FPGA flies everything.
- **Trigger:** Owner requirement, 2026-12-21: *"The FPGA should always maintain safe flight. Meaning it must remain stable and avoid obstacles found in the radar and the other sensors."*
- **Relates to:** ADR 0007, ADR 0008, FSCP-S-003, S-005, S-008, F-012, F-013

## Context

ADR 0008 places flight control in ArduPilot on the A53/Linux cores. Under that ADR the FPGA only gates
outputs, and a fault drives the motors-off safe state (S-008). That state is safe on the bench but means a
crash in flight. The owner now requires the FPGA itself to keep the vehicle stable and away from obstacles.

## Proposed decision (option A, runtime assurance / "simplex")

1. **ArduPilot remains the primary flight controller** (ADR 0008 unchanged in that respect).
2. **The PL adds a safety monitor.** It has its own attitude/rate estimate from at least one IMU read
   directly by the PL, and an obstacle picture from the radar and range sensors, also read directly by the PL
   with no Linux dependency (FSCP-F-007).
3. **The monitor checks every ArduPilot setpoint frame** against a verified envelope: attitude and rate
   limits, minimum obstacle distance versus closing speed, setpoint freshness and plausibility, and
   layout match (F-011).
4. **A small recovery controller in the PL** (level, brake to hover, climb or back away from the nearest
   obstacle) takes motor authority when any of these happens:
   - ArduPilot output is stale, missing or implausible.
   - The envelope or obstacle limit is about to be violated.
   - The A53 or Linux fails.
   Authority returns to ArduPilot only after a defined recovery condition and hysteresis.
5. **The recovery controller is deliberately minimal.** It is fixed-point, bounded and analyzable, and is
   verified by simulation, golden vectors and formal properties. It is a recovery function, not a general
   autopilot. Its gains are vehicle-specific parameters, not invented here.
6. **Fault response becomes two-level:**
   - In flight, the response to ArduPilot or A53 faults is FPGA recovery.
   - Motors-off (S-008) applies when disarmed, on the bench, on the emergency cut (S-009), or when the
     FPGA itself is lost (unconfigured, PL supervisor fault, power).
   - Loss of the FPGA in flight is a residual hazard. It needs independent mitigation, such as a
     parachute or a separate minimal controller, to be decided by hazard analysis.

## Requirement changes (proposed, apply on acceptance)

- F-012: add a carve-out. The PL recovery controller and safety monitor are authored here; general flight
  control remains ArduPilot.
- F-013: the in-flight fault response is FPGA recovery, not motors-off.
- S-008: the motors-off state applies when disarmed, on the bench, on emergency cut, or on loss of the FPGA.
- New FSCP-F-014 (PL safety monitor and recovery controller), F-015 (PL-direct obstacle sensing), S-011
  (documented coverage limits: which faults the FPGA can and cannot recover from).

## Honest limits

"Always" cannot be absolute. The FPGA cannot recover from its own failure, power loss, loss of all IMUs,
structural or propulsion failure, or obstacles its sensors cannot see. S-011 makes those limits explicit
instead of implied.

## Consequences

- New PL blocks:
  - IMU SPI front end.
  - Fixed-point attitude estimator, such as a complementary filter.
  - Radar/range front ends and an obstacle map.
  - Envelope monitor, recovery controller and authority switch.
- The ESC power and arming design must let the PL drive motors in flight when the A53 is down (carrier thread).
- Radar and range sensor interfaces join the pin plan as an obstacle group once the carrier thread picks parts.
- Formal verification (SymbiYosys) of the authority switch moves up the roadmap.
