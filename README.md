# Flight Safety and Control Processor (FSCP)

[![Android debug APK](https://github.com/tmassey1979/flight-safety-control-processor/actions/workflows/android-apk.yml/badge.svg)](https://github.com/tmassey1979/flight-safety-control-processor/actions/workflows/android-apk.yml)

**A purpose-built, FPGA-based flight-safety and control-computing architecture for research and prototyping.**

FSCP's end goal is a specialized computing system for a passenger eVTOL: it receives and validates aircraft data, maintains a coherent view of system state, evaluates operator intent, supports dedicated real-time stability/control computing, and independently supervises critical computing behavior. The system—not the operator's raw input or a general-purpose mission computer—retains authority over which requests are permissible.

> **Safety boundary:** This repository is for architecture research, requirements engineering, and offline simulation. It is not flight software, a certified airborne system, or instructions for building a passenger-carrying aircraft controller. No code here is approved to command real actuators or control a real aircraft.

## Core principle

**The operator requests; the safety-governed computing system determines what is permissible.**

Operator intent is evaluated against a separately specified and verified operating envelope and valid aircraft-state information. The architecture must support explicit accept, constrain, reject, and unavailable/degraded outcomes. Operator input never directly drives actuator outputs.

## End-state chip goals

1. Parallel, time-aware acquisition and validation of multiple sensor/data sources.
2. Coherent aircraft-state data with explicit freshness, validity, provenance, uncertainty, and disagreement status.
3. A non-bypassable safety-governance boundary between operator intent and downstream control computation.
4. Dedicated, bounded-latency compute resources for real-time stability/control functions (architecture and abstract simulation only in this repository phase).
5. Independent safety supervision, fault detection, containment, and explicit degraded/unavailable reporting.
6. Deterministic data movement, bounded queues, deliberate memory hierarchy, and measurable worst-case timing.
7. A protected output-authority boundary; this project phase uses only a mock sink.
8. A path toward genuinely independent computing, clock/reset, power, and data domains where required by future safety analysis.

The target is not peak throughput alone. The design objective is predictable end-to-end behavior under normal load, overload, and defined faults. No numeric timing or safety target is assumed until justified by aircraft-level requirements and analysis.

## Development platform: AMD Kria K26

**The K26 is a prototype and research platform—not the final chip definition.** It is used to validate selected architectural concepts, data contracts, resource partitioning, and non-actuating FPGA/processor prototypes. Its existing processor mix, memory system, interfaces, and single-module constraints must not limit the eventual custom architecture.

- FPGA fabric: prototype parallel ingress, bounded data paths, monitoring, and hardware/software partition concepts.
- Dual Cortex-R5F: prototype selected real-time supervisory services and compare execution modes; not independent system redundancy.
- Quad Cortex-A53/Linux: development, diagnostics, user interface, communications, and noncritical services.
- On-chip memory: experiment with bounded-latency buffers and local data placement.
- External DDR4: characterize contention and fault assumptions; do not assume ECC or deterministic latency.
- Exact SOM revision, carrier board, clocking, I/O, power, and thermal details must be recorded before board-specific claims.

The eventual chip may use a substantially different processor mix, custom execution engines, memory hierarchy, interconnect, and independent safety partitions. Those choices must be derived from requirements and measured models—not copied from K26 limitations.

## Architecture workstreams

1. Sensor acquisition, per-source bounded queues, timestamps, integrity, and data-quality monitoring.
2. Timebase, coherent state-data assembly, and state-estimation interfaces.
3. Non-bypassable command safety governance.
4. Dedicated real-time stability/control compute partition (abstract architecture only).
5. Independent safety supervision and fault containment.
6. Memory hierarchy, local storage, interconnect, DMA/data movement, and resource topology.
7. Protected output-authority concept (no physical outputs in this project phase).
8. Timing, determinism, resource utilization, fault injection, and requirements traceability.
9. K26 prototype mapping and eventual custom-chip trade studies as separate architecture layers.

## Repository map

- `docs/architecture/` — end-state goals, system decomposition, interfaces, and data-flow concepts.
- `docs/requirements/` — preliminary measurable functional, timing, and safety requirements.
- `docs/decisions/` — architecture decision records and rationale.
- `docs/hardware/` — K26 prototype platform baseline.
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
