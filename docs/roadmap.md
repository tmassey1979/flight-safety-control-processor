# Development Roadmap

## Phase 0 — Project foundation
- [x] Create private repository and project charter.
- [x] Establish initial architecture and requirement identifiers.
- [x] Record FPGA-first decision and safety boundaries.
- [ ] Select exact K26 SOM/carrier board revision and toolchain.
- [ ] Establish CI conventions and issue labels.

## Phase 1 — Architecture model
- [ ] Define typed sensor, state, intent, decision, health, and authorization contracts.
- [ ] Define deterministic event/time model.
- [ ] Implement abstract command-governor model (no flight-control laws).
- [ ] Implement independent supervisor model.
- [ ] Implement mock output boundary that only records/rejects decisions.
- [ ] Add unit, property-based, and fault-injection tests.
- [ ] Produce requirements-to-tests traceability report.

## Phase 2 — Timing and resource model
- [ ] Define provisional timing budgets with explicit assumptions and review.
- [ ] Model message age, queue bounds, backpressure, and deadline misses.
- [ ] Estimate FPGA/R5F partition resource needs.
- [ ] Benchmark identified hardware/toolchain configurations.
- [ ] Record worst-case observed latency and jitter.

## Phase 3 — FPGA prototype (development bench only)
- [ ] Validate board-specific interfaces and clock/reset architecture.
- [ ] Prototype non-actuating sensor-ingress and timestamping blocks.
- [ ] Add hardware health and data-integrity monitoring.
- [ ] Verify behavior under reset, clock, and communication faults.
- [ ] Keep physical actuator interfaces out of scope pending separate safety review.

## Phase 4 — Independent safety-case research
- [ ] Identify applicable aviation system safety and software/hardware assurance standards.
- [ ] Perform preliminary hazard analysis with qualified aerospace safety specialists.
- [ ] Analyze common-cause failures, independent power/computing domains, and sensor/actuator redundancy.
- [ ] Define verification evidence and certification pathway before flight-related integration.

## Release gate

No phase transition is automatic. Each phase requires documented evidence and review. Passing offline tests does not establish flightworthiness.
