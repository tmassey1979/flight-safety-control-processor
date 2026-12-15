# FSCP System Architecture — Initial Proposal

## Purpose and authority

FSCP is a proposed specialized computer that monitors aircraft state, validates operator intent, and retains authority over permitted behavior. This document defines architectural boundaries, not flight-control laws, gains, motor mixing, actuator commands, or flight-ready implementation details.

Three authorities are separated:
1. **Intent source:** operator or mission computer proposes a desired outcome.
2. **Flight-control authority:** evaluates requests against a verified operating envelope.
3. **Safety authority:** independently monitors data validity, execution health, deadlines, and output authorization. It can inhibit an invalid command path and request a separately engineered response.

No operator, Linux process, mission planner, or communications link has a direct path to actuator outputs.

## Functional partitions

### Sensor ingress fabric
- Interfaces with selected sensor channels.
- Captures timestamps and data provenance.
- Detects malformed, stale, missing, out-of-range, or inconsistent measurements.
- Separates acquisition health from state estimation.

### State-estimation service
- Consumes validated measurements.
- Publishes a time-consistent estimate with quality, confidence, and validity metadata.
- Exposes uncertainty and degraded status.
- Treats fast attitude-related sensing and slower navigation measurements according to their different characteristics.

### Command safety governor
- Receives operator/mission intent and the current validated state.
- Applies an independently specified, versioned operating-envelope policy.
- Produces an explicit decision: accept, constrain, reject, or request a defined degraded response.
- Records the reason and source-state reference.
- Has no bypass path to the protected output boundary.

### Stability-compute partition
- Consumes only approved intent and valid state information.
- Owns the eventual real-time stability computation.
- Is monitored by a separate safety supervisor.
- In this project phase, models interfaces and timing only; it does not implement real aircraft control laws.

### Independent safety supervisor
- Monitors processor health, task deadlines, data age, sensor validity, estimator health, command authorization, and interface status.
- Uses independent evidence where practicable; it must not simply trust the component it supervises.
- Defines fault containment and safe-state transitions through future safety analysis.
- A watchdog alone is not an adequate safety architecture.

### Protected output boundary
The only conceptual route toward actuator interfaces. It requires explicit authorization, freshness, integrity, and validity checks. The initial simulator uses a mock output sink that records or rejects decisions only. No hardware output drivers or ESC protocol implementation are in scope.

## K26 partitioning hypothesis

| Resource | Proposed role | Boundary |
|---|---|---|
| FPGA fabric | Parallel ingress, timestamping, bounded data movement, monitoring | Hardware is not inherently safe |
| Cortex-R5F | Real-time supervisory services and safety management | Analyze execution time, memory isolation, and failure modes |
| R5F lockstep | Detect selected processor execution discrepancies | Not independent computer redundancy; consider common causes |
| Cortex-A53/Linux | Mission, communications, UI, logging, development | Not a critical-path dependency |
| On-chip memory | Evaluate bounded-latency buffers and state exchange | Measure capacity and contention |
| External DDR | Non-critical data and services where suitable | Do not assume every time-critical access belongs here |

Validate this hypothesis against the exact SOM/board revision, toolchain, and measured resource/timing data.

## Data-flow contracts

Messages should carry source/channel ID, sequence number, acquisition timestamp and clock domain, schema version, validity/quality flags, integrity check, freshness deadline, and explicit degraded/unknown state. Consumers define behavior for stale, missing, contradictory, malformed, or out-of-order data. Silent substitution of plausible-looking values is prohibited.

## Real-time evidence

Measure end-to-end data age, worst-case execution time, worst-case response latency, jitter, deadline misses, queue occupancy, backpressure, fault-detection/containment latency, resource utilization, and memory contention.

Do not invent numeric deadlines before aircraft-level safety requirements and sensor update characteristics are established.

## Fault classes

Model sensor loss/drift/staleness/disagreement; timestamp faults; invalid estimates; command-source corruption or communication loss; missed deadlines and processor lockup; memory/interconnect errors; supervisor disagreement; and output-interface faults or unauthorized attempts. Response depends on the safety assessment; no universal fallback is assumed.

## First-milestone non-goals

- Real aircraft control laws or tuning.
- Motor allocation/mixing or ESC command generation.
- Live actuator interfaces.
- Flight testing or passenger-carrying use.
- Claims of crash prevention or certification.
- Treating K26 lockstep as complete system redundancy.

## Open questions

1. Which exact K26 SOM and carrier board are available?
2. Which sensor interfaces and redundancy classes are required by safety analysis?
3. Which functions need independent hardware partitions versus independently verified software?
4. What clock/timestamp strategy meets allocated data-age requirements?
5. What fault responses are justified for each fault class?
6. What independent computing and power domains are required beyond K26?
