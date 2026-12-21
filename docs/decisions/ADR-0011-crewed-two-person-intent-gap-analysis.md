# ADR 0011: Crewed Two-Person Intent: What the Current Design Cannot Support

- **Status:** Accepted as a constraint (2026-12-21). The program direction is pending the owner's choice.
- **Trigger:** The owner said on 2026-12-21 that they are thinking of lifting two people to about 300 ft with a heavier-duty battery.
- **Relates to:** ADR 0002 (the K26 is a prototype, not the end-state chip), ADR 0007, ADR 0010, FSCP-SYS-007, S-003, S-006, S-007, S-011

## Context

The README already names a passenger eVTOL as FSCP's end goal and states that nothing here is approved to control a real aircraft. Until now the hardware work has been sized as a small uncrewed prototype: one K26 SOM, a custom carrier, onboard ESCs, and the FPGA flying the vehicle (ADR 0010). Carrying people changes the severity of every failure from "lose the vehicle" to "injure or kill the occupants and people on the ground". A 300 ft ceiling is also too low for a parachute to open reliably on every failure, and too high to survive an uncontrolled fall.

## What the current design cannot support (plainly)

1. **A single point of failure in flight control.** One K26 runs all flight control. If the FPGA, its configuration, its clock, its power, or the SOM fails, the vehicle has no controller. FSCP-S-011 already lists FPGA loss as unrecoverable. With people on board that is not acceptable.
2. **No independent lanes.** The supervisor shares silicon, clock, reset and power with what it monitors (`fscp_supervisor.sv` says so). The R5F lockstep is not independent redundancy (FSCP-S-004).
3. **Non-ECC DDR and no qualified parts or process.** The K26 DDR is non-ECC. The RTL and software follow no DO-254/DO-178C-style assurance process, and the parts are not qualified for crewed aviation.
4. **The controllers are an untested reference.** The flight controller is a Python reference model plus one RTL block (the mixer), checked only in simulation of an illustrative 2 kg vehicle. It has never flown.
5. **Power and propulsion are sized for a small vehicle.** A two-seat multirotor (roughly 450 to 700 kg gross, to be confirmed by the sizing thread) needs a segregated high-voltage battery and propulsion system. That means several independent power buses so one battery, bus or ESC fault cannot take out enough motors to lose control. Battery thermal-runaway containment is also needed. None of that is in the current carrier design.
6. **No hazard analysis, test program or regulatory path.** No FHA, FMEA or fault tree has been done. In the US a two-occupant powered-lift aircraft is outside Part 103 ultralight rules (single occupant, empty-weight limit). Flying one needs an airworthiness path: for example an experimental certificate, or the Special-LSA category for powered-lift up to two occupants under the 2025 MOSAIC rule, whose manufacturer provisions start July 2026 and require consensus standards. It also needs an appropriately certificated pilot.

## What a crewed version would need (minimum, for planning)

- **Redundant flight control:** at least three independent flight-control lanes, each with its own sensors, power and clock. Cross-lane voting goes to the actuators, with one lane allowed to be dissimilar. Every lane must be able to fly the vehicle alone.
- **Propulsion that tolerates faults:** a propulsion layout and power segregation where any single motor, ESC, battery-string or bus failure leaves controlled flight. A layout that also survives a second failure is preferred. That rules out a flat quad, and likely needs coaxial X8 or more rotors on independent buses.
- **Whole-aircraft recovery:** a ballistic parachute or equivalent, with its deployment envelope matched to the operating altitude and the hover/low-speed regime.
- **A formal safety process:** FHA, PSSA/SSA, FMEA and fault trees with quantitative targets. Development assurance for the FPGA and software (a DO-254/DO-178C-style approach), ECC memory or a qualified alternative, and qualified components.
- **Staged testing:** uncrewed subscale vehicle, then uncrewed full scale (ballasted, tethered), then crewed tethered, then crewed free flight. Each stage needs hazard-analysis approval.

## Decision

1. **Crewed operation is prohibited for this design** (new FSCP-S-012). The current K26-based single-lane system, and any hardware built from this repository, shall not carry people.
2. The current FPGA flight-control work continues as a **subscale, uncrewed prototype**. It is labelled that way in the code, docs and simulator. It is still useful: the blocks (estimator, controllers, mixer, governor) are the building blocks a redundant lane would reuse.
3. The crewed program needs its own architecture decision, covering the lane count, voting, power segregation, recovery system and regulatory path. That decision is the owner's, informed by the vehicle-sizing work.

## Requirement changes

- New **FSCP-S-012**: hardware and software from this repository shall not be used to carry people. Crewed use requires a separate architecture with independent redundant flight control, fault-tolerant propulsion and power, a recovery system, a completed safety assessment, and an airworthiness approval.
