# ADR 0001: FPGA-First Real-Time Architecture

- **Status:** Proposed
- **Date:** 2026-12-14
- **Scope:** Initial K26 prototype architecture

## Context

The project needs predictable real-time processing, parallel sensor ingress, explicit command authorization, and independent monitoring. A general-purpose Linux application alone is not an appropriate foundation for these determinism and criticality goals.

## Decision

Use an FPGA-first architecture on AMD Kria K26 as the initial research platform:
- FPGA fabric for parallel ingress, timestamping, deterministic data movement, and hardware-monitoring experiments.
- Cortex-R5F for real-time supervisory services.
- Cortex-A53/Linux for non-critical mission, communications, UI, and development services.
- An independent safety-supervision concept that monitors the critical path.
- Offline simulation and mock interfaces only in the first milestone.

## Alternatives

1. **Linux-only critical controller:** not selected because general-purpose scheduling and services complicate deterministic timing assurance.
2. **R5F-only:** potentially simpler, but does not exploit FPGA parallelism for ingress and monitoring.
3. **FPGA-only:** not selected initially because supervisory policy, diagnostics, and model iteration benefit from a real-time processor alongside the fabric.

## Consequences

- Define precise hardware/software partition boundaries.
- FPGA logic is not inherently safe; it requires verification and fault analysis.
- Lockstep detects selected execution discrepancies but does not create independent computer or power redundancy.
- Timing/resource claims require measurements on the exact board and toolchain.
- K26 is a prototype platform, not a passenger-aircraft certified controller.

## Revisit when

The exact board is selected, timing/resource measurements exist, independent fault-containment requirements are documented, and a safety assessment identifies redundancy required beyond K26.
