# Flight Safety and Control Processor (FSCP)

**FPGA-first, deterministic flight-envelope protection and stability-computing research platform.**

FSCP explores a specialized real-time processing architecture, initially targeting the AMD Kria K26. The system concept gives the flight computer authority to validate and constrain operator requests while continuously monitoring aircraft state and computing-system health.

> **Safety boundary:** This repository is for architecture research, requirements engineering, and offline simulation. It is not flight software, a certified airborne system, or instructions for building a passenger-carrying aircraft controller. No code here is approved to command real actuators or control a real aircraft.

## Core principle

**The operator requests; the flight computer decides what is permissible.**

Operator intent is evaluated against a separately specified and verified operating envelope. The system may accept, constrain, reject, or request a defined degraded response. Operator input never directly drives motor commands.

## Initial platform

- AMD Kria K26 SOM as the first prototyping target.
- FPGA fabric for parallel deterministic data-path and hardware-monitoring experiments.
- Cortex-R5F for real-time supervisory functions and fault handling.
- Cortex-A53/Linux for non-critical mission, communications, logging, and development services.
- Offline simulation and verification before any hardware-in-the-loop work.

The K26 is a development platform, not a complete or certified safety solution. Lockstep execution alone does not provide independent computer, power, sensor, or actuator redundancy.

## Architecture workstreams

1. Sensor acquisition and data-quality monitoring.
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

Create an offline executable model of architecture boundaries and safety-governor decision flow. Establish requirement IDs, test scenarios, timing budgets, and fault-injection hooks before implementing FPGA logic.

**Status:** Early architecture phase — no flight-ready implementation exists.

## Run the offline model tests

Requires Python 3.11 or newer:

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

GitHub Actions runs the same unit-test command on pushes to `main` and pull requests targeting `main`. A configured workflow is not evidence of a passing run; check the Actions tab for the actual result.
