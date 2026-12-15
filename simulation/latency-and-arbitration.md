# Deterministic latency and arbitration simulation

This model extends the idealized periodic source schedule with a single,
non-preemptive service resource and bounded independent waiting queues. It is
an offline discrete-event simulation. It does not access hardware, sensors,
actuators, or wall-clock time.

## Inputs

- A source period and phase for each synthetic source.
- A positive waiting-queue capacity per source. The in-service item does not
  consume waiting-queue capacity.
- A positive service duration per source.
- Either round-robin arbitration or fixed priority. For fixed priority, the
  profile order is highest to lowest priority.
- An optional common end-to-end deadline.

All time values are integer nanoseconds. Arrivals are generated in the
half-open interval `[start_ns, end_ns)`. Once generated, the simulator drains
all accepted queued work before returning, so the last completion may occur
after `end_ns`.

## Measurements

Per completed sample: arrival, service start/end, queue wait, service duration,
end-to-end latency, and deadline miss. Per source: offered arrivals, completed
samples, capacity drops, deadline misses, maximum waiting depth, maximum wait,
and maximum end-to-end latency. It also records first/last service-start times
and the maximum gap between consecutive service starts for each source. This
gap is a starvation/fairness diagnostic; the model does not impose a universal
starvation threshold. The aggregate result reports the corresponding worst
observed values and simulation makespan.

When a waiting queue is full, the newly arriving sample is rejected. Existing
queued samples are not evicted. This is a deliberate, explicit policy for the
model, not a recommendation for a real safety-critical system.

## Synthetic workload matrix

These are starting points for comparative experiments, not real sensor rates.
Use the same workload parameters and horizon for both arbitration policies.

| Workload | Source periods / phases (ns) | Service time (ns) | Queue capacity |
| --- | --- | --- | --- |
| Underloaded | A: 20/0, B: 30/5 | A/B: 2 | A/B: 2 |
| Saturation | A: 10/0, B: 10/0 | A/B: 5 | A/B: 4 |
| Overloaded | A: 8/0, B: 8/0 | A/B: 5 | A/B: 3 |
| Phase alignment | A: 10/0, B: 10/0; compare with B: 10/5 | A/B: 4 | A/B: 4 |
| Hot source | Hot: 2/0, Quiet: 20/0 | Hot/Quiet: 5 | Hot/Quiet: 2 |

The nominal offered service load is the sum of service-time / period for each
source. Values below one are underloaded; one is saturation; above one is
overloaded. Phase alignment can still create transient queue pressure even
when average load is unchanged.

Use identical profiles, capacities, service times, and horizons to compare
round-robin with fixed priority. Inspect per-source metrics: a good aggregate
maximum can hide starvation or unfairness. The hot-source test also checks
that capacity drops are attributed to the correct source.

## Limits

This first model assumes one shared service resource, constant non-preemptive
service duration per source, ideal periodic arrivals, no interrupt cost, no
context-switch cost, no DMA or memory-bus contention, and no clock drift,
transport jitter, burst delivery, queue synchronization cost, or execution
interference. It does not represent FPGA/R5F implementation timing. The
parameters are synthetic experiment inputs, not aircraft sensor rates,
hardware benchmarks, timing guarantees, or flight-control requirements.

The model is not flight software and must not be connected to real actuators.
