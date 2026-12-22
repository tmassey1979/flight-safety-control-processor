# Architecture Decision Records

Newest decisions last. "Owner decision" means Terry made the call; the ADR records the reasoning and the consequences.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-fpga-first-architecture.md) | FPGA-first architecture on the AMD Kria K26 | Accepted |
| [0002](0002-k26-prototype-not-end-state.md) | The K26 is a prototype platform, not the end-state chip | Accepted |
| [0003](0003-hybrid-compute-memory-topology.md) | Hybrid clustered compute and tiered memory as a working hypothesis | Proposed |
| [0004](ADR-0004-domain-oriented-compute-and-operator-authority.md) | Domain-oriented compute and operator authority | Accepted (direction) |
| [0005](ADR-0005-rtl-language-and-verification.md) | SystemVerilog RTL; Verilator/Icarus, SVA, golden vectors | Accepted (owner decision, 2026-12-21) |
| [0006](ADR-0006-custom-k26-carrier.md) | Custom K26 carrier and PL I/O allocation rules | Accepted (carrier), Proposed (pin plan) |
| [0007](ADR-0007-onboard-escs-on-custom-carrier.md) | Onboard ESCs, gated by the output-authority boundary | Accepted (owner decision, 2026-12-21) |
| [0008](ADR-0008-flight-control-from-open-source-autopilot.md) | Flight control laws from an integrated ArduPilot | Superseded by 0010 |
| [0010](ADR-0010-fpga-runtime-assurance-stability-and-avoidance.md) | The FPGA flies the vehicle: estimation, stabilization, 8-motor mixing and obstacle avoidance in the PL | Accepted (owner decision, 2026-12-21) |
| [0011](ADR-0011-crewed-two-person-intent-gap-analysis.md) | Crewed two-person intent: gap analysis; this design shall not carry people; the FPGA work continues as a subscale uncrewed prototype | Accepted as a constraint |
| [0012](ADR-0012-crewed-triple-lane-architecture.md) | Crewed vehicle: three independent flight-control lanes, voting at the motors, 16 motors on 4+ isolated buses, independent parachute, formal safety process | Accepted in direction; deferred to the later stage by ADR 0013 |
| [0013](ADR-0013-subscale-first-growth-path.md) | Build the uncrewed subscale vehicle (one K26, up to 8 motors) first; keep a growth path to the crewed vehicle (parameterised motor count and mixer, one output interface, reserved lane pins) | Accepted (owner decision, 2026-12-22) |

## Requirement changes from these decisions (2026-12-21)

- FSCP-S-005 revised: actuator outputs only from the output-authority boundary (was: no physical actuator path).
- Added FSCP-S-008 (hardware motors-off safe state), S-009 (independent arming interlock and emergency cut), S-010 (bench-test procedure).
- Added FSCP-S-011 (FPGA maintains stable flight, documented coverage limits) and F-014 (PL-direct obstacle sensing and avoidance); revised F-012 and F-013 and clarified S-008 (ADR 0010).
- Added FSCP-S-012 (no crewed use of this design; ADR 0011).
- Added FSCP-SYS-010 to SYS-013 (triple-lane flight control, fault-tolerant propulsion and power, independent recovery system, safety assessment before crewed flight; ADR 0012).
- Added FSCP-F-011 (up to 8 motors, validated layout), F-012 and F-013 (first written for ArduPilot, revised by ADR 0010).
