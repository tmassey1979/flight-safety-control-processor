# Deterministic source-rate schedule

The offline model includes an idealized periodic event scheduler for independent
sensor sources. Each source has a configurable period and phase. Events carry
a source-local monotonically increasing sequence number and an idealized
timestamp.

The scheduler uses half-open intervals `[start_ns, end_ns)`, so adjacent
interval calls do not duplicate boundary events. If simulation begins after a
source's phase, elapsed sequence numbers are skipped rather than renumbered;
this makes a late-start condition visible to downstream sequence-gap checks.

This is not a model of a real sensor clock. It excludes oscillator drift,
timestamp quantization, clock-domain crossings, transport jitter, bursty
delivery, source reset/wraparound, and scheduling interference. The periods
are experimental inputs, not proposed aircraft sensor rates.
