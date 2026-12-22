# ADR 0013: Build the Subscale Vehicle First, Keep a Growth Path to the Crewed Vehicle

- **Status:** Accepted (owner decision, 2026-12-22: "Let's just plan for a smaller one now and support that greater power later")
- **Changes:** ADR 0012 moves from "do now" to the planned later stage. Its requirements (SYS-010 to SYS-013) stay in force for any crewed vehicle.
- **Relates to:** ADR 0007, ADR 0010, ADR 0011, ADR 0012, FSCP-F-011, S-012

## Decision

0. **First build: 8 motors, octo X** (owner, 2026-12-22, after the single-motor-failure comparison in `docs/architecture/fpga-flight-control.md` section 3a). The 4- and 6-motor layouts stay supported by configuration.

1. **Now:** the uncrewed subscale vehicle has one K26 on the custom carrier, onboard ESCs, up to 8 motors, and flight control in the PL (ADR 0010). This is the active build and verification target.
2. **Later:** the higher-power, two-person vehicle follows ADR 0012: three lanes, voting at the motors, 16 motors, isolated buses and a parachute. That work is deferred: the lane-link and voter RTL, the CCDL protocol, the 16-motor mixer tables and the full-size simulator.
3. **Don't block the growth path.** Choices made now must allow it:
   - The motor count, geometry and mixer tables are generated parameters (`gen_mixer_tables.py`), not fixed in the RTL. The mixer interface can widen beyond 8 outputs.
   - The motor-command output sits behind one interface, so the subscale ESC drive can later be replaced by voter links (RS-485) with no change to the control laws.
   - Bank 66 lane-board pins (CCDL, `vote_tx/rx`, `lane_id`) stay reserved in the pin plan.
   - Control gains and limits are parameters scaled from vehicle mass, inertia and the motor model, so a heavier vehicle is a re-tune, not a rewrite.
   - FSCP-S-012 is unchanged: the subscale design does not carry people.
