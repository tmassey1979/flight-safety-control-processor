# Flight Safety and Control Processor (FSCP)

**FPGA-first, deterministic flight-envelope protection and stability-computing research platform.**

FSCP is designed specifically around the **AMD Kria K26 SOM**. The system concept gives the flight computer authority to validate and constrain operator requests while continuously monitoring aircraft state and computing-system health.

> **Safety boundary:** This repository is for architecture research, requirements engineering, and offline simulation. It is not flight software, a certified airborne system, or instructions for building a passenger-carrying aircraft controller. No code here is approved to command real actuators or control a real aircraft.

## Core principle

**The operator requests; the flight computer decides what is permissible.**

Operator intent is evaluated against a separately specified and verified operating envelope. The system may accept, constrain, reject, or request a defined degraded response. Operator input never directly drives motor commands.

## Fixed compute platform

- **AMD Kria K26 SOM** — fixed target for the FSCP compute architecture.
- FPGA fabric — parallel deterministic data-path and hardware-monitoring experiments.
- Dual Cortex-R5F — real-time supervisory research; standalone versus lockstep mode remains an analyzed design choice.
- Quad Cortex-A53/Linux — non-critical mission, communications, logging, and development services.
- On-chip memory — evaluate for bounded-latency critical buffers and state exchange.
- External DDR4 — account for the documented non-ECC memory configuration in the safety and fault analysis.
- Offline simulation and verification before any hardware-in-the-loop work.

The exact K26 carrier board and SOM grade/revision are still to be selected. Carrier-board I/O, power, clocking, thermal design, and connector pin mapping are not assumed until that selection is made.

The K26 is a development platform, not a complete or certified safety solution. Lockstep execution alone does not provide independent computer, power, sensor, or actuator redundancy.

## Architecture workstreams

1. Sensor acquisition, per-source bounded queues, timestamping, and data-quality monitoring.
2. Aircraft-state estimation interface and confidence reporting.
3. Non-bypassable command safety governor.
4. Stability-compute partition (architecture and simulation only).
5. Independent safety supervisor and fault containment.
6. Protected actuator-interface concept (no physical outputs in this project phase).
7. Timing, determinism, resource utilization, and fault-injection verification.

## Repository map

- `docs/architecture/` — system decomposition, interfaces, and data-flow concepts.
- `docs/requirements/` — measurable functional, timing, and safety requirements.
- `docs/decisions/` — architecture decision records and rationale.
- `docs/hardware/` — K26 platform baseline and carrier-board selection.
- `simulation/` — offline models and verification harnesses; never connected to real actuators.
- `verification/` — test strategy, fault scenarios, and evidence.

## Development principles

- Safety requirements precede implementation.
- Every requirement must have a verification method and traceable evidence.
- Deterministic worst-case behavior matters more than peak throughput.
- Critical paths must not depend on Linux or external services.
- Faults must be detected, contained, and reported; unknown states are not healthy.
- Preserve design history, failed experiments, and test evidence.
- Never claim a build, simulation, or test passes unless it was run and recorded.

## First milestone

Build an offline executable model of architecture boundaries, sensor-ingress behavior, and safety-governor decision flow. The current model includes typed sensor samples, freshness and sequence checks, coherent snapshots, bounded per-source queues with explicit overflow reporting, an idealized deterministic source-rate scheduler, and a discrete-event latency/arbitration model. The latency model compares round-robin and fixed-priority service under synthetic workloads and records queue wait, end-to-end latency, drops, and deadline misses. A resource-topology model now compares shared, dedicated, and grouped independent service lanes using the same synthetic workloads. Establish requirement IDs, test scenarios, timing budgets, and fault-injection hooks before implementing FPGA logic.

**Status:** Early architecture phase — no flight-ready implementation exists.

## Run the offline model tests

Requires Python 3.11 or newer:

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

GitHub Actions runs the same unit-test command on pushes to `main` and pull requests targeting `main`. A configured workflow is not evidence of a passing run; check the Actions tab for the actual result.
