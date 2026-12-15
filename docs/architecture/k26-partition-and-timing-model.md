# K26 Prototype Partition and Timing Model

**Status:** Proposed development-platform mapping  
**Platform:** AMD Kria K26 SOM; carrier-board and exact SOM revision must be confirmed  
**Scope:** Experiments that inform the end-state FSCP architecture. This is not a flight-ready design.

## 1. Purpose and boundary

The K26 is a **prototype platform**, not the final chip architecture. We use it to test selected data contracts, FPGA ingress concepts, bounded buffering, processor partitioning, memory placement, and timing/resource models. We must record which end-state question each experiment informs and what it cannot prove.

Do not force the end-state design to fit the K26's existing processor mix, memory system, or carrier-board interfaces.

## 2. Prototype resource mapping

| K26 resource | Candidate prototype experiment | Limitations to preserve |
|---|---|---|
| FPGA programmable logic | Parallel ingress, source tagging, timestamping, framing, sequence/integrity checks, bounded queues, data-movement experiments | FPGA logic is not inherently safe; resource and timing results are device/build-specific |
| Cortex-R5F | Selected real-time supervisory-service and deadline-monitor experiments | Shared module/common-cause limitations remain |
| R5F lockstep mode | Compare selected execution-discrepancy detection and availability tradeoffs | Not an independent computer or power domain |
| Cortex-A53/Linux | Development tools, UI, mission-level services, communications, diagnostics, logs | Not a critical-path prerequisite |
| BRAM/UltraRAM | Bounded local buffers, metadata, and local data-placement experiments | Capacity is limited and competes with other fabric uses |
| External DDR4 | Characterize shared-memory traffic, contention, and noncritical storage | Do not assume ECC or deterministic access latency; verify exact board configuration |
| Carrier interfaces | Bench-only sensor-data emulation and diagnostics where appropriate | No physical actuator path in this project phase |

## 3. Prototype partition hypothesis

1. **Ingress fabric:** parallel data capture and metadata validation experiments.
2. **Time/data fabric:** timestamp domains, bounded queues, controlled transfers, and contention experiments.
3. **State-data interface:** coherent snapshot assembly and explicit validity/freshness/provenance reporting in simulation first.
4. **Safety-governance model:** preserve the abstract accept/constrain/reject/unavailable boundary; no operational flight policy.
5. **Stability/control compute architecture:** model required workload classes, resource isolation, data locality, and timing contracts without implementing aircraft control laws.
6. **Supervisor model:** explore independent observation, deadline/health reporting, and fault-containment boundaries; explicitly identify shared failure modes.
7. **Noncritical services:** A53/Linux development, display, mission-level tools, communications, and logs.
8. **Output boundary:** simulation-only mock sink; no real output drivers or actuator protocols.

## 4. Data contract requirements

Every sensor sample and derived state snapshot should carry, as applicable:
- source identifier and source sequence number;
- acquisition timestamp and clock-domain identity;
- payload version and length;
- validity and integrity status;
- sample age at consumption;
- explicit missing, duplicate, out-of-order, overflow, and timeout indicators;
- provenance and uncertainty metadata for derived state.

A consumer must not treat absence of an error flag as proof of freshness. Invalid, stale, incoherent, or untraceable inputs must be represented explicitly.

## 5. Timing and resource contract

Each modeled partition should identify:
- activation/event source and input availability;
- deadline class and allocated processing budget (only when justified);
- queue capacity, ownership, and overflow/backpressure behavior;
- memory location, access pattern, and arbitration dependencies;
- data-transfer and synchronization overhead;
- clock source and timestamp uncertainty;
- overload behavior and health observation;
- worst-case timing under specified synthetic or measured interference.

Use worst-case and tail-latency measurements, not average latency alone. Include memory traffic, interrupt load, cold start, thermal variation, clock/reset behavior, and fault injection in the measurement plan. Clearly label simulated versus measured results.

## 6. End-state questions K26 experiments should inform

- Which ingress functions benefit from FPGA parallelism?
- Which records need local memory versus shared memory?
- What are the costs of shared, grouped, and dedicated service resources?
- How do memory and interconnect contention change worst-case latency?
- Which partitions need isolation and independent monitoring?
- Which functions cannot be credibly validated on a single K26 module and require a future multi-domain architecture?

## 7. Safety boundary

This repository phase is for architecture research and offline simulation. It does not implement flight-control laws, actuator commands, motor/ESC protocols, or operational tuning. No simulated or K26 bench result establishes that the system can prevent all crashes or is suitable for passenger-carrying aircraft. Independent hardware, power, sensor, software, and development-assurance work would be required for any safety-critical deployment.
