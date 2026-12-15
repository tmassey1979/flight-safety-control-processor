# ADR 0003: Hybrid Clustered Compute and Tiered Memory as Working Hypothesis

- **Status:** Proposed for evaluation
- **Date:** 2026-12-14
- **Supersedes:** None
- **Related:** ADR 0002 (K26 prototype-only)

## Context

The end-state FSCP must process concurrent data and compute workloads while controlling worst-case latency, memory contention, and fault propagation. A centralized shared pool risks unpredictable contention. A fully distributed design improves locality but can duplicate resources and increase exchange/synchronization complexity.

## Decision

Use a **hybrid clustered compute and tiered-memory topology as the working hypothesis**, not a frozen implementation.

The logical architecture includes parallel ingress clusters, a deterministic data fabric, state-data compute resources, a dedicated real-time compute partition, safety-supervision resources, and a noncritical service cluster.

Memory is modeled in tiers: engine-local storage, partition-local on-chip SRAM, controlled shared on-chip memory, and external bulk memory. Critical data paths should use explicitly owned local storage where justified; shared resources require bounded arbitration and measurable interference.

## Alternatives retained

1. Centralized shared compute/memory.
2. Fully distributed compute with dedicated local memory.
3. Hybrid clustered compute and tiered memory.

All three must be compared under identical workloads, contention, overload, and abstract fault scenarios.

## Consequences

- No processor count, core family, bank count, memory capacity, interconnect, clock, or timing target is selected by this ADR.
- Throughput is evaluated together with worst-case latency, jitter, resource headroom, and fault containment.
- Logical partitions do not imply physical independence; shared clocks, resets, power, routers, and memory controllers must be analyzed.
- The K26 remains a prototype platform only.
- The next simulator increment models compute, memory-bank, and data-movement contention.

## Revisit when

Comparable offline trade studies and, where appropriate, prototype measurements demonstrate that another topology better satisfies the approved workload and fault-containment requirements.
