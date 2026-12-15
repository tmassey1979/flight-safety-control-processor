# ADR-0004: Domain-Oriented Compute and Operator Authority

- **Status:** Accepted as an architectural direction; implementation and safety validation pending.
- **Date:** 2026-12-15
- **Context:** The project previously discussed a fixed 16-processor concept. The end-state goal is a purpose-built flight-safety computer that accepts flight-stick, throttle, and mission requests while retaining authority over stability and safety constraints.

## Decision

Do not fix the final chip at 16 processors or any other arbitrary processor count. Define functional, timing, data, and assurance domains first. Select the physical processor mix and specialized engines only after workload characterization, worst-case timing analysis, resource contention studies, power/thermal tradeoffs, and fault-independence analysis.

The operator interface is request-based. Operator intent must pass through a non-bypassable safety-governance boundary. The system may accept, constrain, reject, or mark a request unavailable/degraded. Operator controls cannot disable stability protections or bypass the protected output boundary.

The architecture will explicitly separate sensor acquisition/validation, state estimation, operator-intent capture, safety governance, stability/control computation, mission/trajectory management, propulsion/vehicle-health monitoring, independent supervision, deterministic data movement, and noncritical UI/communications/logging. These are logical domains and do not imply one physical processor per domain.

## Consequences

- The 16-processor proposal is retained as a historical candidate, not a requirement.
- The MAUI control station will show operator requests separately from governed requests, downstream computation, and reported feedback.
- The offline simulator will model policy outcomes and fault behavior without implementing aircraft-specific control laws or actuator output.
- Processor allocation is deferred until representative workloads and timing/resource requirements exist.
- K26 remains a prototype platform and does not constrain the final chip architecture.
- No software simulation, K26 prototype, or synthetic limit establishes flightworthiness.

## Rejected alternatives

- **Fix 16 processors now:** rejected because no workload, timing, independence, or power evidence justifies that count.
- **Let the operator directly command propulsion:** rejected because it bypasses the required safety-governance boundary.
- **Allow a general override to disable safety constraints:** rejected because it defeats the system's defining authority model.
