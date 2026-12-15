# K26 Partition and Timing Model

**Status:** Proposed development architecture  
**Target:** AMD Kria K26 on the KR260 Robotics Starter Kit  
**Scope:** Processor partitioning, data ownership, timing contracts, and simulation boundaries. This is not a flight-ready design.

## 1. Platform baseline

The KR260 provides the K26 Zynq UltraScale+ MPSoC, FPGA programmable logic, quad Cortex-A53 application processors, dual Cortex-R5F real-time processors, 4 GB non-ECC DDR4, on-chip block RAM and UltraRAM, and carrier-level networking and expansion interfaces.

The board is a bench-development platform. Its interfaces, power arrangement, memory configuration, and single-computer architecture do not establish suitability for an airborne safety controller.

## 2. Proposed partitioning

| Partition | Candidate implementation | Responsibility | Must not become |
|---|---|---|---|
| Sensor ingress | FPGA programmable logic | Parallel capture, source tagging, timestamping, framing, sequence and integrity checks | A source of assumed-valid measurements |
| Time and data fabric | FPGA logic + bounded on-chip buffers | Common timebase, deterministic buffering, explicit overflow reporting, controlled transfers | An unbounded shared-memory queue |
| State-estimation interface | Isolated real-time service; initially simulated | Publish coherent state snapshots with age, validity, source provenance, and confidence metadata | A consumer of stale or silently substituted data |
| Command safety governor | Isolated real-time service; initially simulated | Accept, constrain, reject, or declare unavailable based on independently defined policy results | A bypassable convenience layer |
| Safety supervisor | Independent monitor partition/service | Observe task health, deadline misses, data validity, and partition status; request defined safe-state transitions | A monitor that shares every failure mode with the function it supervises |
| Mission/UI/logging | Cortex-A53/Linux | Displays, communications, planning, diagnostics, and noncritical logging | A prerequisite for the critical path |
| Output boundary | Simulation-only mock sink | Record authorized abstract decisions and reject all other records | A real actuator, motor, ESC, or flight-control interface |

The table describes a partitioning hypothesis. Actual fault containment and independence must be demonstrated, not inferred from processor names or FPGA placement.

## 3. Processor-role hypothesis

- **Programmable logic:** parallel ingress, timestamping, integrity checks, bounded queues, watchdog/event capture, and deterministic data movement.
- **Cortex-R5F pair:** evaluate isolated real-time supervisory services and fault monitoring. Compare standalone and lockstep configurations for their different diagnostic and availability tradeoffs. Lockstep is not independent computer redundancy.
- **Cortex-A53/Linux:** development tooling, operator-facing UI, mission-level services, communications, and logs. Loss or restart of Linux must not silently invalidate the real-time model.
- **On-chip BRAM/UltraRAM:** reserve for small, bounded, latency-sensitive buffers and metadata where resource analysis supports it.
- **External DDR4:** use for noncritical bulk storage and Linux workloads in the initial model. The KR260's documented DDR4 is non-ECC; do not assume error correction or deterministic access latency.

No numeric deadline or control-loop frequency is declared here. Those values require a hazard-derived requirement, a documented sensor/data model, and measured worst-case timing on the selected hardware/toolchain.

## 4. Data contract requirements

Every sensor sample and derived state snapshot should carry, as applicable:

- source identifier and source sequence number;
- acquisition timestamp and clock-domain identity;
- payload version and length;
- validity and integrity status;
- sample age at consumption;
- explicit missing, duplicate, out-of-order, overflow, and timeout indicators.

A consumer must not treat absence of an error flag as proof of freshness. Invalid, stale, incoherent, or untraceable inputs must be represented explicitly and cause a defined degraded or unavailable result in the abstract model.

## 5. Timing contract

Each partition will eventually have a timing contract containing:

- activation/event source;
- input availability deadline;
- maximum allowed processing time;
- output deadline;
- maximum queue depth and overflow behavior;
- clock source and timestamp uncertainty;
- overload behavior;
- watchdog/health observation;
- measured worst-case execution time under specified interference.

Use worst-case and tail-latency measurements, not average latency alone. Include contention, cold start, thermal variation, memory traffic, interrupt load, and fault injection in the measurement plan.

## 6. Simulation milestones

1. Model multiple asynchronous sensor sources with timestamps, sequence numbers, validity, and injected faults.
2. Add a common-time snapshot assembler that detects stale, missing, duplicated, out-of-order, and mutually inconsistent records.
3. Model supervisor observations and deadline/heartbeat failures.
4. Preserve the existing fail-closed abstract governor and mock output boundary.
5. Add traceability from each requirement to one or more automated tests.
6. Only after the model and timing assumptions are reviewed, map selected non-actuating functions onto K26 programmable logic and processor partitions.

## 7. Safety boundary

This repository phase is for architecture research and offline simulation. It does not implement flight-control laws, actuator commands, motor/ESC protocols, or operational tuning. No simulated result establishes that the system can prevent all crashes or is suitable for passenger-carrying aircraft. Independent hardware, power, sensor, software, and development-assurance work would be required for any safety-critical deployment.
