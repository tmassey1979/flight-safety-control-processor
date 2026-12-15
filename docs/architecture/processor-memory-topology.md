# Candidate Processor and Memory Topology

**Status:** Candidate architecture baseline for trade studies; not a frozen design.
**Platform strategy:** End-state design is independent of the AMD K26 prototype.
**Scope:** Logical compute/memory partitioning and offline resource modeling. No aircraft control laws, actuator interfaces, or flight implementation.

## 1. Design objective

The end-state FSCP should provide predictable, bounded data movement and execution across multiple specialized processing resources. The design must avoid turning one shared processor, memory controller, or interconnect into an uncontrolled contention point.

Optimize jointly for:
- worst-case end-to-end latency and jitter;
- bounded queueing and explicit overload behavior;
- throughput under concurrent workloads;
- memory locality and transfer overhead;
- fault containment and justified independence;
- power, thermal limits, area, and implementation cost;
- verifiability and reproducible timing evidence.

Peak operations per second is not a sufficient selection metric.

## 2. Candidate baseline: hybrid distributed compute

Adopt a **hybrid clustered topology as the working hypothesis**:

1. **Ingress clusters:** source-facing parallel capture and validation resources. Each cluster owns bounded ingress storage and metadata queues.
2. **Deterministic data fabric:** explicit message/descriptor movement between partitions. Traffic classes, ownership, arbitration, queue capacity, and backpressure are visible in the architecture.
3. **State-data compute cluster:** resources for assembling coherent, time-aligned state records and tracking validity/provenance. Its exact compute mix remains open.
4. **Dedicated real-time compute partition:** reserved processing and local memory for the critical stability/control workload class. Its internal algorithms are out of scope; the architecture must give it a separately budgeted compute and data path.
5. **Safety-supervision partition:** separate resources for observing health, deadlines, data quality, and authorization status. Its independence must be established by fault analysis, not inferred from a separate software task.
6. **Noncritical service cluster:** mission interface, communications, diagnostics, logging, and development services. It must not consume unbounded resources needed by critical partitions.
7. **Protected boundary:** an explicit authorization and validity boundary. Offline simulation terminates at a mock sink.

This is a logical partitioning proposal, not a claim that each partition needs a separate chip or processor. A partition may map to FPGA logic, a specialized engine, a real-time processor, or a combination after workload and fault analyses.

## 3. Processor-resource classes

Do not select core counts or instruction-set families yet. First characterize workload classes and required properties.

| Resource class | Primary responsibility | Required architectural properties |
|---|---|---|
| Parallel ingress engines | Capture and validate independent source streams | Parallelism, bounded buffering, timestamp provenance, predictable service |
| Data-movement engines | Move owned records between local and shared storage | Explicit descriptors, bounded queues, isolation, observable completion/faults |
| State-data compute resources | Build and publish coherent state records | Deterministic data access, traceable inputs, bounded completion |
| Dedicated real-time compute resources | Host the critical stability/control workload class | Reserved capacity, local data access, bounded execution and interference |
| Safety-supervision resources | Observe critical health and authorization state | Independent evidence paths, bounded detection/reporting, fault containment |
| General-purpose service processors | UI, mission, communications, logging, development | Contained best-effort behavior; no critical-path dependency |

Specialized fixed-function or reconfigurable engines may accelerate well-defined repetitive operations, but their interfaces must be explicit and independently verifiable. General-purpose processors remain useful for orchestration and complex services; neither class should be assumed universally superior.

## 4. Candidate memory hierarchy

Use a tiered hierarchy with explicit ownership.

### Tier 0 — Local registers and engine-local storage
- Registers, small local memories, and scratchpads close to each execution resource.
- Hold short-lived working sets, descriptors, and latency-sensitive records.
- Ownership and maximum occupancy are statically defined for critical paths.
- Locality reduces shared-fabric traffic but consumes area and may duplicate data.

### Tier 1 — Partition-local on-chip SRAM
- Banked SRAM/BRAM-class storage assigned to logical partitions or clusters.
- Separate queues and buffers where isolation or predictable access matters.
- Prefer explicit producer/consumer ownership and bounded transfers over implicit global sharing.
- Memory protection, ECC/parity, scrub strategy, and error response are requirements to analyze, not assumed features.

### Tier 2 — Shared on-chip memory
- Used for exchange and common records where sharing is justified.
- Banked and arbitrated; critical traffic must have documented service bounds.
- Avoid uncontrolled many-to-many access and hidden cache-coherence dependencies on critical paths.
- Model bank conflicts, arbitration, access granularity, and read/write interference.

### Tier 3 — External memory
- Bulk logs, noncritical mission data, larger buffers, and workloads that tolerate variable latency.
- Critical partitions must not rely on unbounded external-memory access.
- ECC, controller behavior, refresh, contention, and worst-case access time must be verified for any chosen technology.

This tiering is a starting point. Exact capacity, number of banks, widths, port counts, ECC scheme, and bandwidth remain unallocated until workload envelopes and technology constraints are known.

## 5. Interconnect and data movement

The candidate fabric should support:
- explicit source/destination ownership and message descriptors;
- multiple traffic classes with documented arbitration;
- bounded ingress and egress queues;
- admission control or backpressure before overflow;
- separate accounting for payload movement and metadata/control traffic;
- measurable transfer latency, queue wait, contention, and service gaps;
- fault visibility for timeout, corruption, access denial, and transfer failure;
- partition-level access permissions and isolation.

A network-on-chip, crossbar, segmented bus, or hybrid of these remains open. Compare candidates using identical synthetic traffic and include contention at memory banks and DMA endpoints—not just compute-resource contention.

Do not assume separate logical channels imply physical independence. Shared routers, clocks, resets, power rails, memory controllers, and arbitration logic remain potential common-cause dependencies.

## 6. Topology alternatives

| Candidate | Advantages | Main risks | Current disposition |
|---|---|---|---|
| Centralized shared compute and memory | Simple programming model; fewer duplicated resources | Shared bottlenecks, interference, large fault domains, difficult worst-case bounds | Baseline for comparison only |
| Fully distributed dedicated compute and local memory | Strong locality and clear ownership; less routine contention | Duplication, expensive cross-partition exchange, synchronization complexity, integration cost | Comparison candidate |
| Hybrid clustered compute and tiered memory | Balances locality, sharing, resource efficiency, and partitioning | Requires careful fabric, bank, arbitration, and fault-domain design | **Working hypothesis** |

The hybrid is not yet proven best. It must outperform alternatives on defined workload scenarios and remain acceptable under fault and overload scenarios.

## 7. Resource allocation principles

- Reserve compute and memory capacity for critical partitions before allocating best-effort work.
- Do not permit noncritical workloads to consume critical queue slots or unbounded memory bandwidth.
- Keep ownership and transfer lifetimes explicit.
- Treat dynamic scheduling as a feature requiring proof of bounded behavior, not a default.
- Prefer static or admission-controlled allocation for workloads requiring strong timing guarantees.
- Record resource utilization and headroom per partition; aggregate utilization can hide local saturation.
- Model fault containment separately from performance topology.

## 8. Required trade-study scenarios

All values are synthetic until workload evidence is available.

1. Nominal concurrent traffic across all partitions.
2. Simultaneous bursts at multiple ingress clusters.
3. One saturated source while other sources remain active.
4. Concurrent local-memory and shared-memory demand.
5. DMA transfer bursts overlapping compute demand.
6. Bank conflicts and read/write contention.
7. Best-effort service overload while critical reservations remain active.
8. One resource or link unavailable, with explicit partition consequences.
9. Clock-domain and reset-domain disturbances represented abstractly.
10. Repeated deterministic runs to verify reproducibility.

For each scenario report per-partition arrivals, completed work, drops, queue depths, queue wait, service time, end-to-end latency, deadline misses, service gaps, memory-bank occupancy, interconnect utilization, and resource headroom. Include worst-case and per-source results; do not report only averages or aggregate throughput.

## 9. Next modeling increments

Build the offline model in this order:
1. Add multiple resource types with explicit service capacity and bounded queues.
2. Add partition-local memory banks and shared memory banks.
3. Add data-transfer descriptors and separate transfer service from compute service.
4. Add arbitration and contention at each bank/link.
5. Add critical versus best-effort traffic classes and admission rules.
6. Add abstract resource/link faults and observable degraded outcomes.
7. Compare centralized, fully distributed, and hybrid layouts using the same workload fixtures.

Keep the simulator deterministic and parameterized. It must label all values as synthetic and must not encode operational aircraft control logic.

## 10. Decisions deliberately deferred

- Number and type of processor cores.
- Number and type of specialized execution engines.
- Exact FPGA family or custom silicon process.
- Memory capacity, bank count, width, and ECC implementation.
- NoC/crossbar/bus selection and topology.
- Clock rates, control-loop rates, sensor rates, and numeric deadlines.
- Physical redundancy, power-domain partitioning, and safety integrity allocation.

These require system-level workload definitions, hazard analysis, technology evaluation, and measured prototypes. K26 measurements can inform selected questions but do not define the final chip.
