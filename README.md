# Flight Safety and Control Processor (FSCP)

[![Android debug APK](https://github.com/tmassey1979/flight-safety-control-processor/actions/workflows/android-apk.yml/badge.svg)](https://github.com/tmassey1979/flight-safety-control-processor/actions/workflows/android-apk.yml)

**A purpose-built, FPGA-based flight-safety and control-computing architecture for research and prototyping.**

FSCP's end goal is a specialized computing system for a passenger eVTOL: it receives and validates aircraft data, maintains a coherent view of system state, evaluates operator intent, supports dedicated real-time stability/control computing, and independently supervises critical computing behavior. The system—not the operator's raw input or a general-purpose mission computer—retains authority over which requests are permissible.

> **Safety boundary:** This repository is for architecture research, requirements engineering, and offline simulation. It is not flight software, a certified airborne system, or instructions for building a passenger-carrying aircraft controller. No code here is approved to control a real aircraft. As of ADR 0007 the custom K26 carrier may include onboard ESCs, but they may only be driven through the protected output-authority boundary with hardware safe-state and arming interlocks (FSCP-S-005, S-008 to S-010). As of ADR 0010, the FPGA itself runs flight control (stabilization, motor mixing, obstacle avoidance). That control code is authored and verified here. Motor outputs are bench-only until a hazard analysis and staged testing approve otherwise. Nothing here is flight-certified. **This design must not carry people** (FSCP-S-012, ADR 0011): the K26 single-lane flight controller is a subscale, uncrewed prototype.

## Current decisions and specification (updated 2026-12-21)

| Area | Decision | Where it is recorded |
|---|---|---|
| Prototype platform | AMD Kria K26 SOM (prototype, not the end-state chip) | ADR 0001, ADR 0002 |
| RTL language and verification | SystemVerilog; Verilator/Icarus simulation, SVA assertions, golden vectors from the Python model | ADR 0005, `hw/README.md` |
| Carrier board | Custom K26 carrier with all IMUs and sensors, power management and ESCs onboard (being designed in Flux.ai) | ADR 0006 |
| PL pin plan | Sensor channel A in HD bank 43 and channel B in bank 44, generated from AMD board and package files | `docs/hardware/k26-custom-carrier-io-plan.md` |
| Onboard ESCs | Allowed, driven only from the output-authority boundary, with a hardware motors-off safe state, an independent arming interlock and emergency cut, and a bench-test procedure | ADR 0007, FSCP-S-005 (revised), S-008, S-009, S-010 |
| Motor count and layouts | 4, 6 or 8 motors (owner, 2026-12-22): quad, hex, octo or coaxial X8, chosen as a validated configuration. An invalid layout keeps every motor off. Single-motor loss: 8 motors land normally; 6 motors land after a hard transient; 4 motors cannot survive it. Subscale motor: T-Motor MN5008 on 6S (estimate). **First build: 8 motors** (owner, 2026-12-22); 4 and 6 stay supported | FSCP-F-011, S-011, `docs/architecture/fpga-flight-control.md` section 3a |
| Flight control | The FPGA flies the vehicle: state estimation, rate/attitude/altitude/position control, 8-motor mixing and radar obstacle avoidance in the PL, independent of Linux. Operator and mission inputs are setpoint requests checked by the governor. ArduPilot (ADR 0008) was superseded the same day | ADR 0010, FSCP-F-012, F-013, F-014, S-011 |
| Chip emulator | Cycle-accurate C# model of `fscp_core`, checked cycle for cycle against the RTL, and shown in the app's CHIP tab | `hw/README.md`, `docs/control-station.md` |
| Missions and radio link loss | The FPGA flies a pre-loaded mission. If the radio link drops, it keeps flying the mission and takes the link back if it returns; if the link never returns, it finishes the mission and returns home. Low battery, the geofence and GNSS loss always override. Only a received kill command cuts the motors (in hardware). No link, no arming | FSCP-F-015, S-013, `docs/architecture/fpga-flight-control.md` section 3c |
| Altitude ceiling | 400 ft above takeoff by default. Higher only with an FAA waiver entered in the app (number, ceiling, valid dates, holder, area), which the flight controller checks against GNSS time before arming | FSCP-S-013, `docs/architecture/fpga-flight-control.md` section 3c |
| Ground elevation | USGS ground data loaded before takeoff: the 400 ft limit and the trip home follow the ground, with a 30 m tree clearance (setting). Without the data, height is above takeoff | FSCP-S-013, `docs/architecture/fpga-flight-control.md` section 3c |
| Battery telemetry | A 42-byte state frame at 5 Hz on the radio downlink: each pack's voltage, current and charge, the low-battery state, time until the return trigger, position and mode. Bytes 0 to 39 can be reused for satellite | FSCP-F-015, FSCP-S-013, `docs/architecture/fpga-flight-control.md` section 3d |
| Build order | **Now:** the uncrewed subscale vehicle (one K26, up to 8 motors, FPGA flight control). **Later:** the higher-power vehicle. The design keeps the motor count, mixer and gains as parameters, so it can grow without a rewrite | ADR 0013 |
| Crewed use (later stage) | Planned for a later stage (owner, 2026-12-22; first chosen as "crewed now" on 2026-12-21): two occupants. The 300 ft crewed goal was dropped by the owner on 2026-12-22. Three independent K26 flight-control lanes with voting at the motors, 16 motors on 4+ isolated power buses, an independent parachute, and a formal safety process. Lead motor candidate: Geiger HPD20 with MC300 controllers (RS-485 input). Nothing flies with people until the safety assessment and airworthiness approval are done | ADR 0011, ADR 0012, FSCP-S-012, SYS-010 to SYS-013 |
| Still open | SOM grade (commercial or industrial), Vivado version, ESC protocol and pins, sensor part numbers, hazard analysis | `docs/roadmap.md` |

The full decision history is in [`docs/decisions/`](docs/decisions/README.md), and the requirements with their change notes are in [`docs/requirements/initial-requirements.md`](docs/requirements/initial-requirements.md).

## Core principle

**The operator requests; the safety-governed computing system determines what is permissible.**

Operator intent is evaluated against a separately specified and verified operating envelope and valid aircraft-state information. The architecture must support explicit accept, constrain, reject, and unavailable/degraded outcomes. Operator input never directly drives actuator outputs.

## End-state chip goals

1. Parallel, time-aware acquisition and validation of multiple sensor/data sources.
2. Coherent aircraft-state data with explicit freshness, validity, provenance, uncertainty, and disagreement status.
3. A non-bypassable safety-governance boundary between operator intent and downstream control computation.
4. Dedicated, bounded-latency compute resources for real-time stability/control functions. On the K26 prototype the flight controllers run in the FPGA PL (ADR 0010).
5. Independent safety supervision, fault detection, containment, and explicit degraded/unavailable reporting.
6. Deterministic data movement, bounded queues, deliberate memory hierarchy, and measurable worst-case timing.
7. A protected output-authority boundary; the RTL currently uses a record-only mock sink, and onboard ESC outputs on the custom carrier may only be fed from that boundary (ADR 0007).
8. A path toward genuinely independent computing, clock/reset, power, and data domains where required by future safety analysis.

The target is not peak throughput alone. The design objective is predictable end-to-end behavior under normal load, overload, and defined faults. No numeric timing or safety target is assumed until justified by aircraft-level requirements and analysis.

## Development platform: AMD Kria K26

**The K26 is a prototype and research platform—not the final chip definition.** It is used to validate selected architectural concepts, data contracts, resource partitioning, and non-actuating FPGA/processor prototypes. Its existing processor mix, memory system, interfaces, and single-module constraints must not limit the eventual custom architecture.

- FPGA fabric: prototype parallel ingress, bounded data paths, monitoring, and hardware/software partition concepts.
- Dual Cortex-R5F: prototype selected real-time supervisory services and compare execution modes; not independent system redundancy.
- Quad Cortex-A53/Linux: development, diagnostics, user interface, communications, and noncritical services.
- On-chip memory: experiment with bounded-latency buffers and local data placement.
- External DDR4: characterize contention and fault assumptions; do not assume ECC or deterministic latency.
- Carrier: custom (ADR 0006). Exact SOM grade, clocking, power, and thermal details must be recorded before board-specific claims.

The eventual chip may use a substantially different processor mix, custom execution engines, memory hierarchy, interconnect, and independent safety partitions. Those choices must be derived from requirements and measured models—not copied from K26 limitations.

## Architecture workstreams

1. Sensor acquisition, per-source bounded queues, timestamps, integrity, and data-quality monitoring.
2. Timebase, coherent state-data assembly, and state-estimation interfaces.
3. Non-bypassable command safety governance.
4. Dedicated real-time stability/control compute partition: PL flight control and obstacle avoidance (ADR 0010).
5. Independent safety supervision and fault containment.
6. Memory hierarchy, local storage, interconnect, DMA/data movement, and resource topology.
7. Protected output-authority boundary gating up to 8 onboard ESC outputs (ADR 0007, FSCP-F-011, F-013).
8. Timing, determinism, resource utilization, fault injection, and requirements traceability.
9. K26 prototype mapping and eventual custom-chip trade studies as separate architecture layers.

## Repository map

- `docs/architecture/` — end-state goals, system decomposition, interfaces, and data-flow concepts.
- `docs/requirements/` — preliminary measurable functional, timing, and safety requirements.
- `docs/decisions/` — architecture decision records and rationale.
- `docs/hardware/` — K26 prototype platform baseline and the custom-carrier PL pin plan.
- `hw/` — SystemVerilog RTL for the FSCP fabric, testbenches, constraints and `run_sims.sh`.
- `simulation/` — offline models and verification harnesses; never connected to real actuators.
- `verification/` — test strategy, fault scenarios, and evidence.
- `src/Fscp.ControlStation.*/` — Avalonia (C#) visualization-only control station for Android, Windows, Linux and Raspberry Pi. See `src/Fscp.ControlStation.UI/README.md`.
- `src/Fscp.FlightLimits/` — maximum altitude rule used by the app: 400 ft above ground, higher only with a valid FAA waiver.
- `src/Fscp.Terrain/` — USGS ground elevation download, offline storage, and height rules that follow the ground. See `docs/architecture/ground-elevation.md`.
- `docs/control-station.md` — UI architecture, runtime boundary, and fidelity roadmap.
- `src/Fscp.ControlStation.Core/Services/FscpSimulationEngine.cs` — deterministic cross-platform C# execution of the offline sensor-ingress and abstract governor contracts.

## Development principles

- Define the end-state requirements before choosing the final processor topology.
- Keep prototype constraints separate from product requirements.
- Safety requirements precede implementation.
- Every requirement must have a verification method and traceable evidence.
- Deterministic worst-case behavior matters more than peak throughput.
- Critical local behavior must not depend on Linux or external services.
- Faults must be detected, contained, and reported; unknown states are not healthy.
- Preserve design history, failed experiments, and test evidence.
- Never claim a build, simulation, or test passes unless it was run and recorded.

## Current modeling baseline

The offline model includes typed sensor samples, freshness and sequence checks, coherent snapshots, bounded per-source queues with explicit overflow reporting, an idealized deterministic source-rate scheduler, a discrete-event latency/arbitration model, and a resource-topology model comparing shared, dedicated, and grouped service lanes under synthetic workloads. These are architecture experiments, not aircraft timing evidence.

**Status:** Early architecture and simulation phase — no flight-ready implementation exists.

## Run the offline model tests

Requires Python 3.11 or newer:

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

GitHub Actions runs the same unit-test command on pushes to `main` and pull requests targeting `main`. The Android debug APK workflow builds the Android control-station app and publishes an installable APK artifact when successful. A configured workflow or badge is not evidence of a passing run; check the Actions tab for the actual result.
