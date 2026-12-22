# ADR 0012: Crewed Vehicle Architecture: Three Independent Flight-Control Lanes

- **Status:** Accepted in direction, **deferred to a later stage** (owner, 2026-12-22: build the smaller vehicle first and support greater power later; see ADR 0013). Originally chosen 2026-12-21 as "redesign for crewed operation now". The details below are a proposal to be refined by hazard analysis.
- **Relates to:** ADR 0010 (the FPGA flies the vehicle), ADR 0011 (crewed gap analysis), FSCP-SYS-007, S-003, S-004, S-007, S-011, S-012
- **Sizing input:** First-pass sizing from the sizing thread, not engineer-reviewed. About 640 kg gross, 8 arms with 16 motors in coaxial pairs, 28S (about 108 V) power, and external ESCs with PWM and CAN.

FSCP-S-012 still applies. Nothing flies with people until this architecture is built, the safety assessment is complete, and an airworthiness approval is granted.

## Decision

### 1. Three flight-control lanes

- **Hardware per lane:** each lane is one K26 SOM on its own copy of the carrier, running the full PL flight controller (ADR 0010).
- **Independence per lane:**
  - its own sensor set: IMUs, baro and GNSS per lane, and obstacle pods shared via the two CAN buses with per-lane receivers;
  - its own power supply from a separate battery bus, with holdup;
  - its own clock and reset.
- **Isolation between lanes:** lanes exchange state over isolated point-to-point cross-channel data links (CCDL). No lane depends on another lane to fly.
- **Dissimilarity:** one lane should be dissimilar, either a different FPGA family or an MCU-based controller, to reduce common-mode design errors (S-007). Which lane is dissimilar, and how, is decided by the PSSA.

### 2. Voting at the motors

- **What each lane sends:** each lane sends its motor command stream to every ESC group with a sequence number and CRC.
- **Voter:** a small voter next to each ESC group applies mid-value select across the valid lane commands. The voter is simple hardware or a CPLD, so it can be verified exhaustively.
- **Lane loss:** a lane that disagrees beyond a threshold, or goes stale, is voted out and reported. With two lanes left the voter keeps flying and annunciates the fault. With one lane left the voter flies on it and commands an immediate landing.
- **Arming and safe state:** the voter output still goes through the arming interlock and emergency cut (S-009).

### 3. Propulsion and power that survive faults

- **Motors:** 16 motors in 8 coaxial pairs.
- **Power buses:** at least four independent battery and power buses. Each bus feeds motors spread symmetrically around the vehicle, so losing one bus leaves a controllable, symmetric thrust set.
- **Mixer:** it gains 16 outputs. Its table set covers loss of any single motor, any single coaxial pair, and any single bus, extending FSCP-F-011.
- **Batteries:** packs have per-string protection and thermal-runaway containment, and every string is monitored by all lanes.

### 4. Whole-aircraft recovery

- **Parachute:** a ballistic parachute sized for gross weight, with deployment logic independent of all three lanes plus a manual pilot handle.
- **Low-altitude gap:** the deployment envelope sets a minimum safe altitude. Hazard analysis must cover the low-altitude gap, which matters with the owner's 300 ft ceiling.

### 5. Pilot interface

- **Inceptors:** redundant (dual or triple sensors) and read by every lane.
- **Annunciation:** independent display of lane health, bus health and parachute readiness.
- **Requests, not direct control:** pilot inputs are requests that each lane's governor evaluates (FSCP-SYS-009, F-013). There is no direct mechanical or electrical path to the motors.

### 6. Safety process (required before any crewed flight)

- **Analyses:** FHA, then PSSA with fault trees and FMEA, then SSA.
- **Development assurance:** at a level set by the FHA. Expect a DO-254/DO-178C-style process for the lanes and the voter.
- **Hardware:** qualified components, with ECC on lane memory or no use of DDR for critical data.
- **Staged testing:**
  1. an uncrewed subscale vehicle (the current 8-motor K26 design, kept working);
  2. uncrewed full-scale ballasted and tethered flights;
  3. crewed tethered flights;
  4. crewed free flight.
- **Regulatory path:** an airworthiness approval, for example experimental or Special-LSA under MOSAIC, plus a pilot with the right certificate.

## Consequences

- The carrier board becomes the **lane board**. It is built three times and gains:
  - CCDL ports;
  - per-lane voter outputs instead of driving ESCs directly;
  - an isolated power input per lane.
  The onboard ESC idea (ADR 0007) applies only to the subscale vehicle. The crewed vehicle uses external ESCs per motor, behind the voters.
- New RTL: CCDL, lane consolidation (cross-lane sensor and state comparison), lane-health monitoring, the voter, and a 16-output mixer with pair and bus failure tables.
- The simulator needs the crewed vehicle model (mass, inertia, rotor inertia, motor time constant, per-motor thrust) from the sizing thread, plus lane-failure injection.
- The owner's statements that "all parts production ready and available" and "Hobbywing H15MD Plus" are noted. Those motors are sold as unmanned industrial products with no crewed certification found, which the PSSA must address.
- The 8-motor uncrewed configuration stays supported as the subscale test vehicle.

## Requirement changes

- New **FSCP-SYS-010**: the crewed vehicle shall have at least three independent flight-control lanes. Each lane shall be capable of controlled flight on its own, with independent sensors, power, clock and reset, and with cross-lane monitoring and voting at the actuators.
- New **FSCP-SYS-011**: crewed propulsion and power shall keep controlled flight after the loss of any single motor, coaxial pair, ESC or power bus.
- New **FSCP-SYS-012**: the crewed vehicle shall have a whole-aircraft recovery system that is independent of the flight-control lanes, with its deployment envelope addressed by hazard analysis.
- New **FSCP-SYS-013**: an FHA, PSSA and SSA, with a development assurance level per function, shall be completed before any crewed flight.
