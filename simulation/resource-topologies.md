# Multi-resource compute, memory, and data-movement experiment

**Model:** `fscp.memory_model.MultiResourcePipelineSimulator`
**Status:** First deterministic pipeline model; synthetic architecture evidence only.

## Purpose

The earlier resource-topology model compared independent service lanes. This model adds a sequence of contended stages so that compute, local/shared memory, and data movement can interfere with one another.

A source emits periodic work. Each source has an explicit route through named resources, for example:

`ingress -> compute-cluster-A -> local-bank-A -> shared-memory-bank -> transfer-link`

Every resource is modeled as one non-preemptive service lane with a bounded waiting queue. Different resources run concurrently. A completed stage transfers its job to the next resource in its route. A full destination queue rejects that transfer and records the loss at the destination resource.

## Model inputs

- Per-source idealized period and phase.
- Ordered resource route for each source.
- Per-resource queue capacity (waiting jobs; excludes the job in service).
- Per-resource constant service duration.
- Round-robin or fixed-priority arbitration among source queues at each resource.
- Optional end-to-end deadline.
- Integer-nanosecond simulation interval.

A resource can represent an abstract compute engine, local memory bank, shared memory bank, DMA engine, or interconnect link. The model does not assign physical meaning to a resource ID.

## Outputs

### Per source
- arrivals, completed end-to-end jobs, and dropped jobs;
- end-to-end deadline misses;
- maximum observed end-to-end latency;
- maximum total queue wait accumulated across the route.

### Per resource
- completed stages and downstream transfer drops;
- maximum waiting-queue depth and queue wait;
- total modeled busy time and utilization in parts per million.

### Per stage
- source and sequence identity;
- stage arrival, service start/end, queue wait, and service duration.

The simulation drains all admitted work after the last generated arrival. Thus makespan can extend beyond the arrival-generation interval. This avoids silently discarding in-flight work at the end boundary.

## First experiments

1. **Shared-bank contention:** two independent compute clusters finish together and serialize at one shared memory bank.
2. **Bank partitioning:** assign those clusters separate banks and compare makespan and per-source latency.
3. **Link contention:** independent local stages feed a shared transfer link.
4. **Queue overload:** saturate a downstream bank and verify destination-specific drops.
5. **Critical/background isolation:** place background traffic on a separate modeled resource and verify it does not consume the critical lane's queue or service.
6. **Arbitration:** compare round-robin and fixed-priority service under the same offered load.
7. **Deadline sensitivity:** compare end-to-end latency to a synthetic deadline and report misses.

## Interpretation and limitations

- This is a deterministic discrete-event model, not a cycle-accurate implementation model.
- Each resource has one service lane and constant service duration.
- Resource IDs are independent in the model. Shared physical routers, controllers, clocks, resets, power, thermal coupling, and common-cause faults are not automatically represented.
- There is no cache coherence, burst transaction behavior, DRAM refresh, ECC, bank row behavior, arbitration overhead, CDC latency, preemption, dynamic clocking, or variable service time.
- A queue drop is an explicit model outcome, not a proposed aircraft response.
- Utilization is based on modeled busy time divided by the global simulation makespan; it is not a hardware utilization estimate.
- All periods, service durations, queue sizes, and deadlines are synthetic. They are not sensor-rate assumptions, aircraft requirements, measured K26 results, or timing guarantees.
- Better makespan or average throughput does not establish a safer design. Review worst-case per-source latency, queueing, drops, deadline misses, resource headroom, and fault assumptions together.

## Safety boundary

This experiment has no hardware I/O, flight-control laws, actuator interfaces, or physical outputs. It is not flight software and must never be connected to real actuators.


## Repeatable architecture candidate fixture

`src/fscp/architecture_scenarios.py` defines one common normalized workload and applies it to three candidate resource layouts:

1. **Centralized:** every workload shares ingress, compute, memory, DMA, and fabric service resources.
2. **Distributed:** each workload receives a dedicated modeled route and local resources.
3. **Hybrid:** inertial and operator-intent traffic, state-data traffic, supervision, and background services are assigned to distinct modeled resource groups.

The fixture includes inertial-source classes, air-data, navigation, supervisor, operator-intent, mission/UI, and logging workloads. Each follows an explicit five-stage path through ingress, compute, memory, DMA, and fabric. All candidates use identical source periods and stage service costs so comparisons are controlled.

The periods, service costs, and queue capacities are deliberately normalized synthetic values. They exist to create repeatable contention patterns and test accounting, not to represent sensor rates, control-loop rates, deadlines, or a proposed chip clock.

Run the candidate fixture through the repository test suite:

```bash
python -m unittest tests.test_architecture_scenarios -v
```

The tests check identical workload membership, deterministic replay, arrival accounting, bounded utilization reporting, explicit hybrid resource separation, and arbitration-policy propagation. They do not declare a winning topology. A future trade-study report should compare per-source latency, drops, queue waits, deadline misses, resource headroom, and fault behavior under multiple workload profiles before recommending a physical mapping.


Generate a machine-readable comparison report from the repository root:

```bash
python scripts/run_architecture_trade_study.py --duration-ns 2000 > topology-report.json
```

The JSON includes aggregate arrival/completion/drop counts, per-source latency and queue-wait metrics, and per-resource queue/utilization metrics for all three candidates. The default duration is only a repeatable fixture horizon; vary it and the workload definitions as part of sensitivity testing. The report intentionally does not rank or select a topology.
