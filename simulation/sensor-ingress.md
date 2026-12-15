# Sensor-ingress simulation

This module is an offline, non-actuating model of the FSCP sensor data fabric.
It validates sample metadata, tracks the latest accepted sample per configured
source, and assembles snapshots with explicit freshness and timestamp-coherence
status.

It intentionally does not decode hardware protocols, access GPIO or FPGA
registers, estimate aircraft state, implement flight-control laws, or command
actuators.

## Current model behavior

- Reject unknown sources, failed integrity flags, malformed metadata, and
  timestamps later than the supplied current time.
- Detect duplicate and out-of-order sequence numbers, timestamp regression, and skipped sequence numbers.
- Degrade the current snapshot when a sequence gap is detected; retain a cumulative missing-sequence count for diagnostics, and clear the current gap flag after a subsequent contiguous sample.
- Report missing and stale sources explicitly.
- Calculate timestamp skew across fresh sources and mark incoherent snapshots
  degraded.
- Preserve the last accepted sample when a newer sample is rejected.

The current digest field is an opaque integrity-presence marker, not a
cryptographic authentication mechanism or checksum implementation. Clock
synchronization error, wraparound, source restart/re-enrollment, and transport
specific framing remain future model work.
