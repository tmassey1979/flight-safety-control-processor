# Flight Safety and Control Processor (FSCP)

[![MAUI Android debug APK](https://github.com/tmassey1979/flight-safety-control-processor/actions/workflows/android-apk.yml/badge.svg)](https://github.com/tmassey1979/flight-safety-control-processor/actions/workflows/android-apk.yml)

**A purpose-built, FPGA-based flight-safety and control-computing architecture for research and prototyping.**

FSCP's end goal is a specialized computing system for a passenger eVTOL: it receives and validates aircraft data, maintains a coherent view of system state, evaluates operator intent, supports dedicated real-time stability/control computing, and independently supervises critical computing behavior. The system—not the operator's raw input or a general-purpose mission computer—retains authority over which requests are permissible.

> **Safety boundary:** This repository is for architecture research, requirements engineering, and offline simulation. It is not flight software, a certified airborne system, or instructions for building a passenger-carrying aircraft controller. No code here is approved to control a real aircraft. As of ADR 0007 the custom K26 carrier may include onboard ESCs, but they may only be driven through the protected output-authority boundary with hardware safe-state and arming interlocks (FSCP-S-005, S-008 to S-010). As of ADR 0010, the FPGA itself runs flight control (stabilization, motor mixing, obstacle avoidance). That control code is authored and verified here. Motor outputs are bench-only until a hazard analysis and staged testing approve otherwise. Nothing here is flight-certified.

## Current decisions and specification (updated 2026-12-21)

| Area | Decision | Where it is recorded |
|---|---|---|
| Prototype platform | AMD Kria K26 SOM (prototype, not the end-state chip) | ADR 0001, ADR 0002 |
| RTL language and verification | SystemVerilog; Verilator/Icarus simulation, SVA assertions, golden vectors from the Python model | ADR 0005, `hw/README.md` |
| Carrier board | Custom K26 carrier with all IMUs and sensors, power management and ESCs onboard (architecture in `docs/hardware/k26-carrier-architecture.md`; schematic in KiCad under `hw/carrier/`, Flux.ai revisited later) | ADR 0006 |
| PL pin plan | Sensor channel A in HD bank 43 and channel B in bank 44, generated from AMD board and package files | `docs/hardware/k26-custom-carrier-io-plan.md` |
| Onboard ESCs | Allowed, driven only from the output-authority boundary, with a hardware motors-off safe state, an independent arming interlock and emergency cut, and a bench-test procedure | ADR 0007, FSCP-S-005 (revised), S-008, S-009, S-010 |
| Motor count and layouts | Up to 8 motors; quad, hex, octo or coaxial X8 as a validated configuration. An invalid layout keeps every motor off | FSCP-F-011 |
| Motor drive and power | **First vehicle (cost-down, 2026-12-22): two MicoAir 55A 4-in-1 AM32 ESCs on a small power distribution and arming board; radar pods and handheld after first flights.** Future option: 4, 6 or 8 motors from one subscale power board (two 4-channel blocks, unused channels unpopulated); 8 3-phase inverter footprints with heavy-duty 60 V MOSFETs (6S, 40 A per channel, confirmed by sizing: T-Motor MN5008 KV400, Tarot X4/X6/X8); hardware safe-state gate and arming/emergency-cut loop; onboard power management with separate A/B sensor rails | ADR 0009, `docs/hardware/k26-carrier-architecture.md` |
| Motor stop and arming | No software in the path. Motors run only while the FPGA refresh toggles and a hardware loop is closed (arming plug, stop switch). Either of two radio kills latches the motors off; losing radio signal does not. Drawn, not built | ADR 0009, FSCP-S-008, S-009, `docs/hardware/k26-carrier-motor-power.md` |
| Logic power | TPS26630 eFuse input, LM5148 5 V, TPS628503 3.3 V I/O, one TPS7A2033 LDO per sensor channel, INA226 rail monitors; sequenced by the K26 (draft schematic) | `docs/hardware/k26-carrier-power-block.md` |
| SOM connectors | QSPI boot, 1.8 V PS I2C level-shifted to 3.3 V, 1.8 V JTAG and Linux console headers (draft schematic) | `docs/hardware/k26-carrier-som-connectors.md` |
| Ethernet and storage | One gigabit port (DP83867, RJ45 with magnetics) and one microSD slot on PS MIO, for loading software and logs. No USB for now (draft schematic) | ADR 0009, `docs/hardware/k26-carrier-ethernet-microsd.md` |
| Flight control | The FPGA flies the vehicle: state estimation, rate/attitude/altitude/position control, 8-motor mixing and radar obstacle avoidance in the PL, independent of Linux. Operator and mission inputs are setpoint requests checked by the governor. ArduPilot (ADR 0008) was superseded the same day | ADR 0010, FSCP-F-012, F-013, F-014, S-011 |
| Lane board (crewed) | **Small uncrewed 8-motor vehicle is built first; crewed is room to grow (Terry, 2026-12-22)**: crewed circuits are footprints/pins only (DNP). Carrier splits into a lane board plus a stacked subscale power board. Crewed vehicle: 3 lane boards, each with its own full sensor set (3 IMUs, 2 baros, 2 GNSS, mags), isolated power from its own battery bus with backup pack, own clock and reset; isolated RS-485 cross-lane links; isolated RS-485 links to 4 ESC-group voters; obstacle pods shared, lanes listen-only. Onboard ESCs only on the subscale vehicle | ADR 0009, ADR 0012, `docs/hardware/k26-lane-board.md` |
| Pilot radio and video | ExpressLRS 2.4 GHz (RadioMaster Boxer + RP3 V2 into the PL) plus two hardware kill paths into the cut loop (ER4 on the pilot transmitter, and a backup 915 MHz radio with its own transmitter that also gives backup flight control); Walksnail Ascent Lite 5.8 GHz video, self-contained, OSD from the A53 over a PS UART. First build: 8 motors | `docs/hardware/k26-carrier-architecture.md` sections 5.5, 5.6 |
| Sensors | Every flight sensor wired to FPGA pins. Dissimilar A/B: IMUs ICM-45686 / BMI088 plus ASM330LHHX third vote, baros BMP384 / MS5611, dual ZED-F9P-04B GNSS with GPS yaw, MMC5983MA onboard and RM3100 off-board mag, PMW3901 optical flow, one INA228 battery monitor per pack on the power distribution board. Housekeeping INA226/TMP117 on PS MIO | `docs/hardware/k26-carrier-sensors.md` |
| Radar and obstacle sensing | 6 obstacle pods (front, left, down on bus A; rear, right, up on bus B), each a TI IWR6843AOP 60 GHz radar plus ST VL53L8CX 8x8 ToF, on two CAN-FD buses read directly by the PL (HP banks 64/65 at 1.8 V). Approved; one IWR6843AOP evaluation board is tested on small obstacles before six pods are built | `docs/hardware/k26-carrier-obstacle-sensing.md`, FSCP-F-014 |
| Chip emulator | Cycle-accurate C# model of `fscp_core`, checked cycle for cycle against the RTL, and shown in the app's CHIP tab | `hw/README.md`, `docs/control-station.md` |
| Still open | SOM grade (commercial or industrial), Vivado version, ESC pins, SOM240 pins for the new HP-bank sensor group, obstacle pod firmware, stock check of selected parts, voter board design, dissimilar lane, production status of every part, hazard analysis | `docs/roadmap.md` |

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
- `docs/hardware/` — K26 prototype platform baseline, custom-carrier architecture and PL pin plan (index in `docs/hardware/README.md`).
- `hw/` — SystemVerilog RTL for the FSCP fabric, testbenches, constraints and `run_sims.sh`.
- `simulation/` — offline models and verification harnesses; never connected to real actuators.
- `verification/` — test strategy, fault scenarios, and evidence.
- `src/Fscp.ControlStation/` — .NET MAUI visualization-only engineering control station.
- `docs/control-station.md` — UI architecture, runtime boundary, and fidelity roadmap.
- `src/Fscp.ControlStation/Services/FscpSimulationEngine.cs` — deterministic cross-platform C# execution of the offline sensor-ingress and abstract governor contracts.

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

GitHub Actions runs the same unit-test command on pushes to `main` and pull requests targeting `main`. The MAUI Android debug APK workflow builds the Android control-station app and publishes an installable APK artifact when successful. A configured workflow or badge is not evidence of a passing run; check the Actions tab for the actual result.
