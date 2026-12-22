# ADR 0008: Flight Control Laws from an Integrated Open-Source Autopilot

- **Status:** Superseded by ADR 0010 (owner decision, 2026-12-21: the FPGA flies the vehicle; ArduPilot is no longer the flight controller). Kept for history.
- **Relates to:** ADR 0007 (onboard ESCs), FSCP-S-005, S-008, S-009, F-011, new F-012 and F-013
- **Scope:** where flight control laws come from and how their outputs reach the ESCs

## Context

The repository has so far excluded flight control laws: the rate and attitude loops, altitude and
position hold, and motor mixing. With onboard ESCs (ADR 0007) and up to 8 motors (FSCP-F-011), the
vehicle needs those laws. The owner considered three options: integrate PX4 or ArduPilot, write custom
laws, or keep them out. The owner chose to **integrate PX4 or ArduPilot** rather than author new
control laws.

## Decision

1. Flight control laws come from an established open-source autopilot, kept as close to upstream as
   practical. This repository does not author or tune control laws (FSCP-F-012).
2. The autopilot runs on the K26 application processors (A53, Linux, PREEMPT_RT kernel) as the
   "stability/control compute" partition of the architecture. Porting it to the R5F is not planned:
   neither autopilot has a ZynqMP R5F port. PX4 uses NuttX and ArduPilot uses ChibiOS on microcontrollers.
3. The autopilot's motor outputs reach the ESCs only through the FSCP output-authority boundary in
   the PL (revised FSCP-S-005). It writes per-motor setpoints to a PL register block. The boundary
   forwards them to the ESC protocol encoders only while the governor's latest decision is
   ACCEPT/CONSTRAIN, is fresh, and the hardware arming interlock (S-009) is closed. Otherwise the outputs
   go to the motors-off state (S-008).
4. Motor layout (quad, hex, octo, coaxial X8; up to 8 motors) is configured in the autopilot's frame
   settings and mirrored in an FSCP layout register. The PL refuses to drive outputs when the two
   disagree or the layout is invalid (F-011).
5. **Autopilot: ArduPilot** (owner choice). Rationale:
   - Upstream ArduPilot already has a Linux HAL with Zynq targets (`libraries/AP_HAL_Linux/hwdef/zynq`,
     `hwdef/ocpoc_zynq`) and an FPGA-register PWM output driver (`RCOutput_ZYNQ`). That is the same pattern
     needed here: motor outputs as memory-mapped PL registers. A K26 board port can start from it.
   - It supports quad, hex, octo and coaxial X8 multirotor frames.
   - PX4 also supports Linux targets and configurable geometry (`CA_AIRFRAME`, `CA_ROTOR_COUNT`), so it is
     a workable fallback. Its licence (BSD-3) is more permissive than ArduPilot's (GPLv3). This matters
     only if modified autopilot binaries are distributed.

## Consequences

- New PL block (future): an autopilot setpoint register block plus ESC protocol encoders (DShot or PWM),
  gated by the output boundary. Its pins join the pin plan as a reviewed "output authority" group once
  the carrier defines the ESC interface.
- The governor's role changes from evaluating abstract intents to authorizing the autopilot's output
  stream: health, freshness, arming, and layout match. It still does no control computation.
- **Open hazard question (FSCP-S-003):** cutting the motors when the autopilot stalls is safe on the
  bench but means a crash in flight. The in-flight response to autopilot faults must be decided by
  hazard analysis before any flight. Until then, outputs are bench-only (S-010).
- Autopilot sensor drivers must read the carrier's sensors. Either the autopilot reads them directly
  over SPI/I2C/UART exposed to Linux, or it reads FSCP's validated snapshot. This is to be decided with
  the carrier design. The snapshot option keeps FSCP's sensor validation in the loop.
- Nothing here is flight-certified. Passenger-carrying use remains out of scope.
