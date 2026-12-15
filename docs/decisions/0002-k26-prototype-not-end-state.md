# ADR 0002: K26 Is a Prototype Platform, Not the End-State Chip

- **Status:** Accepted
- **Date:** 2026-12-14
- **Scope:** FSCP product goals, platform strategy, and architecture boundaries

## Context

The project selected AMD Kria K26 to begin FPGA-first architecture experiments. Treating K26 as the fixed final compute platform would unintentionally constrain the product architecture to its existing processor mix, memory hierarchy, interconnect, I/O, and module-level fault domains.

The intended product is a purpose-built flight-safety and control-computing system. Its goals include parallel sensor/data acquisition, coherent state-data services, non-bypassable safety governance, dedicated real-time stability/control compute resources, independent safety supervision, deterministic data movement, and explicitly analyzed fault containment.

## Decision

K26 is the **development and prototype platform only**.

Use K26 to validate selected concepts and reduce uncertainty:
- FPGA-based parallel ingress and bounded data paths;
- timestamping, data contracts, and fault reporting;
- selected processor-partition and supervisory-service concepts;
- local versus shared memory and data-movement experiments;
- resource contention and timing measurement methods.

The end-state FSCP architecture remains open to a different processor mix, specialized execution engines, custom memory hierarchy, interconnect and DMA architecture, and genuinely independent safety domains. These choices must be derived from requirements, safety analysis, and reproducible trade studies—not copied from K26 constraints.

Every K26 experiment must state which end-state question it informs, what it measures, and what it cannot prove.

## Consequences

- Requirements describe the intended FSCP system unless explicitly marked prototype-specific.
- K26-specific constraints are documented separately from end-state requirements.
- No single K26 module or R5F lockstep configuration is credited as independent computer/power redundancy.
- K26 bench measurements are not automatically transferable to a custom chip.
- The architecture must evaluate worst-case latency, jitter, throughput, memory/interconnect contention, power, thermal limits, and fault containment together.
- The current project phase remains offline modeling and non-actuating bench research only.

## Revisit when

A requirement-driven end-state architecture trade study identifies a materially different platform strategy, or K26 evidence shows a concept cannot be meaningfully validated on the selected prototype.
