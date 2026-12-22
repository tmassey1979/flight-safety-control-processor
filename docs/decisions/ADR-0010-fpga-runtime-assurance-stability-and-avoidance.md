# ADR 0010: The FPGA Flies the Vehicle (Stability and Obstacle Avoidance in the PL)

- **Status:** Accepted (owner decision, 2026-12-21). Supersedes ADR 0008.
- **Trigger:** Owner requirement, 2026-12-21: *"The FPGA should always maintain safe flight. Meaning it must remain stable and avoid obstacles found in the radar and the other sensors."*
- **Options considered:**
  - (A) FPGA safety net over ArduPilot.
  - (B) FPGA filters commands but never flies.
  - (C) The FPGA flies everything: **chosen**.
- **Relates to:** ADR 0007, FSCP-S-003, S-005, S-008, F-011, and revised F-012 and F-013

## Context

ADR 0008 placed flight control in ArduPilot on the A53/Linux cores. The owner then required the FPGA
itself to keep the vehicle stable and away from obstacles. Offered a runtime-assurance design, an
output filter, or full flight control in the FPGA, the owner chose full flight control in the FPGA.

## Decision

1. **All flight control runs in the PL**, independent of Linux and the A53 (FSCP-F-007):
   - state estimation: attitude and rates from the IMUs; altitude from the barometer and range sensors;
     velocity and position from GNSS when available;
   - cascaded control: rate loop, attitude loop, then altitude, velocity and position loops;
   - motor mixing for up to 8 motors in a validated layout (F-011);
   - obstacle avoidance: radar and range returns limit commanded velocity toward obstacles and trigger
     brake or avoid manoeuvres.
2. **Operator and mission inputs are setpoint requests.** Examples are the operator's sticks, ground-station
   commands and A53 mission logic. The FSCP governor accepts, constrains or rejects them before the PL
   controllers act. This is the project's core principle: the operator requests, the system decides.
3. **The A53/Linux side becomes non-critical.** It handles the UI, telemetry, logging, mission planning and
   parameters. Its loss never removes stabilization.
4. **The controllers are this repository's own code.** They are written to the same rules as the rest of the
   RTL:
   - a Python reference model first;
   - golden vectors with an RTL match;
   - SVA and formal properties on the authority and mixer paths;
   - fixed-point arithmetic with bounded latency.
   Gains, limits and rates are vehicle parameters held in registers. None are invented here.
5. **Fault response has two levels:**
   - When a sensor degrades or the governor rejects a request, the PL holds level, then brakes to a hover
     or lands, depending on the fault class (S-003).
   - Motors-off (S-008) applies when disarmed, on the bench, on the emergency cut (S-009), or when the
     FPGA itself is lost.
6. **Reference behaviour can be cross-checked against ArduPilot or PX4 in simulation (SITL).** That is a
   test oracle, not flight code.

## Honest limits

"Always" cannot be absolute. The PL cannot recover from its own failure, power loss, loss of all IMUs,
structural or propulsion failure, or obstacles its sensors cannot see. S-011 requires those limits to be
documented with their mitigations. Writing new flight control laws carries more risk than reusing a
flight-proven autopilot. The verification approach above and staged testing are how that risk is managed:
simulation first, then the bench with props off, then a tethered test, then free flight.

## Consequences

- New PL blocks:
  - sensor front ends (IMU SPI, baro, GNSS UART, radar/range);
  - a fixed-point estimator;
  - the controllers;
  - the mixer;
  - an obstacle map and avoidance;
  - ESC protocol encoders behind the output-authority boundary.
- A vehicle dynamics simulator, in Python and later in the chip emulator, is needed to tune and verify the
  controllers before any hardware.
- The ESC power and arming design must let the PL drive the motors whenever it is healthy, whatever the
  state of the A53. That is a carrier-board item.
- Radar and range sensor interfaces join the pin plan once the carrier thread picks parts.
- Formal verification (SymbiYosys) of the authority switch and mixer moves up the roadmap.
