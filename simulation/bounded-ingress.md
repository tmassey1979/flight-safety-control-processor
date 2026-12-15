# Bounded sensor ingress queues

The offline model now includes one bounded FIFO per configured sensor source.

## Queue behavior

- Capacities are explicit and independently configured per source.
- Enqueue never overwrites an older sample.
- When a queue is full, the incoming sample is rejected and an overflow counter increments.
- Overflow is latched for the lifetime of this model instance and forces the aggregate snapshot to degraded (unless the underlying fabric is already invalid).
- Draining is explicitly budgeted with a maximum number of items per call.
- Per-source depth, high-water mark, accepted count, overflow count, and latch state are observable.

The model intentionally does not select a real hardware scheduling policy or claim a timing bound. The caller supplies the drain budget and current timestamp. Future work will add deterministic event scheduling, source-rate profiles, service budgets, and queueing-latency measurements.

## Important limitation

A queue's configured capacity is a simulation parameter, not a recommendation for flight hardware. Actual sizing requires measured source rates, worst-case service interruption, memory constraints, fault assumptions, and safety analysis. Overflow handling in this model is diagnostic only and is not a certified aircraft response.
