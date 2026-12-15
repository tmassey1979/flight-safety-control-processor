# Independent resource-topology experiment

This experiment extends the single shared service-resource model by assigning
each synthetic source to an explicitly named independent service lane. Sources
assigned to the same lane share that lane's bounded queues and arbitration.
Different lanes progress independently.

## Topologies to compare

Use the same source profiles, queue capacities, per-source service durations,
deadline, and simulation interval for every topology:

1. **Shared:** assign every source to one resource identifier. This should
   reproduce the existing single-resource simulator.
2. **Dedicated:** assign each source a distinct resource identifier. This
   isolates inter-source contention, while preserving each source's own
   arrival and service behavior.
3. **Grouped:** assign sources to named groups. Only members of a group
   contend with one another. For example, a hypothetical "critical-data"
   group and a "background-diagnostics" group can be compared without
   asserting that those are the correct aircraft partitions.

The identifiers are abstract model labels. They do not imply a specific FPGA
fabric, AXI path, DMA channel, processor, memory bank, or implementation.

## Measurements

The result combines per-resource outcomes into per-source metrics and global
worst-observed metrics:

- completed samples and capacity drops;
- queue wait and end-to-end latency;
- deadline misses;
- maximum queue depth and service-start gap;
- total resource count and makespan.

The shared topology is a consistency check: for identical parameters it must
match the established single-resource model. Dedicated resources should show
parallel completion when independent lanes receive simultaneous work. Grouped
resources should isolate contention across groups but retain contention within
each group.

## Interpretation rules

- A shorter makespan is not sufficient evidence of a safer architecture.
  Inspect every source's worst wait, latency, drops, deadline misses, and
  service-start gaps.
- Dedicated lanes remove only the contention represented by the model. They
  do not establish physical independence, freedom from shared clocks/resets,
  memory or interconnect contention, or fault containment.
- A resource lane is modeled as a non-preemptive service resource with the
  existing arbitration policy. Interrupt costs, context switches, clock-domain
  crossing, DMA, shared memory, backpressure, and implementation-specific
  interference remain outside this model.
- All periods, phases, capacities, service durations, and deadlines are
  synthetic inputs. They are not sensor-rate assumptions, hardware
  measurements, aircraft requirements, or timing guarantees.

## Safety boundary

This is an offline architecture experiment only. It has no hardware I/O,
flight-control laws, actuator interface, or physical outputs. It is not flight
software and must never be connected to real actuators.
