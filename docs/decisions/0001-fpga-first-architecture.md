# ADR 0001: FPGA-First Architecture on AMD Kria K26

- **Status:** Accepted for research platform selection
- **Date:** 2026-12-14
- **Scope:** FSCP compute platform and initial partitioning

## Context

FSCP requires parallel sensor-data processing, predictable real-time behavior, explicit command authorization, and independent monitoring. The project owner selected AMD Kria K26 as the fixed compute platform.

## Decision

Use the **AMD Kria K26 SOM** as the fixed target for architecture and prototype development. Use an FPGA-first partition:
- FPGA fabric for parallel ingress, timestamping, deterministic data movement, and hardware-monitoring experiments.
- Cortex-R5F for real-time supervisory services.
- Cortex-A53/Linux for non-critical mission, communications, UI, and development services.
- An independent safety-supervision concept that monitors the critical path.
- Offline simulation and mock interfaces only in the first milestone.

The exact carrier board, SOM grade/revision, and toolchain version remain open configuration items.

## Alternatives

1. Linux-only critical controller: not selected because general-purpose scheduling and services complicate deterministic timing assurance.
2. R5F-only: potentially simpler, but does not exploit FPGA parallelism for ingress and monitoring.
3. FPGA-only: not selected initially because supervisory policy, diagnostics, and model iteration benefit from a real-time processor alongside the fabric.

## Consequences and constraints

- Define precise hardware/software partition boundaries.
- FPGA logic is not inherently safe; it requires verification and fault analysis.
- R5F lockstep detects selected execution discrepancies but does not create independent computer or power redundancy.
- K26 SOM DDR4 is documented as non-ECC; analyze memory faults and avoid assuming ECC protection.
- Timing/resource claims require measurements on the exact board and toolchain.
- K26 is a prototype platform, not a passenger-aircraft certified controller.

## Revisit when

Carrier board, SOM grade/revision, and toolchain are selected; timing/resource measurements exist; independent fault-containment requirements are documented; and a safety assessment identifies redundancy required beyond K26.

## References

- AMD, Kria K26 SOM Data Sheet DS987: https://docs.amd.com/r/en-US/ds987-k26-som
- AMD, K26 product page: https://www.amd.com/en/products/system-on-modules/kria/k26.html
- AMD, Zynq UltraScale+ MPSoC Software Developer Guide UG1137: https://docs.amd.com/r/en-US/ug1137-zynq-ultrascale-mpsoc-swdev
