# Development Roadmap

The roadmap separates the **end-state FSCP product architecture** from the **K26 prototype path**. A prototype milestone is useful only when its evidence is tied to an explicit end-state question. No phase transition is automatic.

## Phase 0 — Project foundation
- [x] Create project repository and charter.
- [x] Establish initial architecture and requirement identifiers.
- [x] Establish FPGA-first direction and safety boundaries.
- [x] Select AMD Kria K26 as the development/prototype platform.
- [x] Establish CI workflow and automated unit-test baseline.
- [x] Select carrier approach: custom carrier (2026-12-21); proposed PL I/O plan in `docs/hardware/k26-custom-carrier-io-plan.md`.
- [ ] Select exact K26 SOM grade/revision (commercial or industrial).
- [ ] Select and pin AMD Vivado/Vitis/embedded software toolchain versions.

## Phase 1 — End-state requirements and architecture
- [x] Define the operator-intent versus system-authority principle.
- [x] Separate sensor ingress, state-data, safety governance, stability/control compute, supervision, and noncritical services.
- [x] State explicitly that K26 is not the final chip definition.
- [x] Define a candidate hybrid clustered compute and tiered-memory topology for evaluation.
- [x] Define preliminary vehicle sensor, logical-port, radio, telemetry, and video interface architecture.
- [x] Record that final processor count is undecided and derive physical resources from functional domains and measured workloads.
- [x] Define operator stick/throttle as governed intent requests, never direct actuator commands.
- [ ] Define workload classes and timing criticality for each end-state partition.
- [ ] Define sensor/source classes, independence assumptions, and data-quality contracts.
- [ ] Define end-state memory hierarchy, local storage, shared memory, interconnect, and data-movement trade criteria.
- [ ] Define independent compute/clock/reset/power/data-domain requirements from safety analysis.
- [ ] Compare centralized, fully distributed, and hybrid compute/memory alternatives using common workload definitions.
- [ ] Establish vehicle-level bandwidth and timing envelopes for sensor, propulsion-feedback, radio, telemetry, and video traffic.

## Phase 2 — Offline architecture simulation
- [x] Implement typed sensor, state, intent, decision, health, and authorization contracts.
- [x] Implement abstract command-governor model (no flight-control laws).
- [x] Implement mock output boundary that only records/rejects decisions.
- [x] Implement sensor-ingress validation and bounded per-source queues.
- [x] Implement deterministic source-rate schedule and latency/arbitration model.
- [x] Implement shared, grouped, and dedicated service-resource topology model.
- [x] Implement multi-stage compute/memory/interconnect contention model with bounded per-resource queues.
- [x] Add initial .NET MAUI visualization shell with synthetic telemetry, sensor fault toggles, read-only mission preview, and mock-only propulsion feedback.
- [x] Integrate a deterministic C# simulator for bounded sensor ingress, source freshness, abstract governor decisions, fault injection, recording and replay.
- [x] Add schematic projected 3D vehicle visualization driven by recorded attitude frames.
- [x] Add an offline environmental-awareness model for abstract object tracks and conservative separation-risk labels (no sensor drivers or maneuver generation): `src/fscp/environmental_awareness.py`.
- [ ] Show environmental awareness in the control station app.
- [ ] Add a simulation-only pilot-controls page with requested-versus-governed input display.
- [ ] Add policy-decision trace and active-constraint visualization.
- [ ] Add operator-input fault scenarios: stuck, malformed, stale, and implausible/rate-anomalous requests.
- [x] Add a vehicle dynamics simulator and a Python reference flight controller (estimator, cascaded control, mixer, obstacle avoidance) (ADR 0010): `src/fscp/flight`, plan in `docs/architecture/fpga-flight-control.md`.
- [ ] Fixed-point twin of the flight-control reference and golden vectors for the PL RTL.
- [ ] Add cross-language golden-vector tests comparing Python and C# model outputs.
- [ ] Build and run the control station app on Android, Windows and Raspberry Pi; capture build and runtime evidence.
- [x] Test shared-bank contention, bank partitioning, link contention, queue overflow, and critical/background lane isolation.
- [x] Add a common normalized workload fixture for centralized, distributed, and hybrid candidate topologies.
- [ ] Add common-time snapshot consistency and explicit cross-source disagreement scenarios.
- [ ] Add variable/burst service demand and explicit DMA transfer-size cost model.
- [ ] Add critical versus best-effort admission and reservation policy comparisons.
- [ ] Add abstract resource/link faults and safety-supervisor fault-injection model.
- [ ] Produce requirements-to-tests traceability report.

## Phase 3 — K26 prototype planning and bench validation
- [ ] Confirm exact K26 SOM/carrier configuration and hardware documentation.
- [ ] Pin reproducible toolchain and build environment.
- [ ] Map only selected experiments to FPGA, R5F, A53, BRAM/UltraRAM, and DDR.
- [ ] Characterize prototype timing, memory contention, and resource use.
- [ ] Evaluate clock, reset, isolation, and fault behavior on the bench.
- [ ] Implement PL flight control: IMU/baro/GNSS/radar front ends, fixed-point estimator, rate/attitude/altitude/velocity loops, 8-motor mixer, obstacle avoidance (ADR 0010, FSCP-F-012, F-014, S-011).
- [ ] Add PL setpoint register block and ESC protocol encoders for up to 8 motors, gated by the output boundary, layout check and arming interlock (FSCP-F-011, F-013, S-008, S-009).
- [ ] Write the actuator bench-test procedure (props off, current-limited supply, physical kill switch) (FSCP-S-010).
- [ ] Hazard analysis of in-flight fault responses and the FPGA-loss residual hazard before any flight (FSCP-S-003, F-013, S-011).
- [ ] Staged testing: simulation, then bench with props off, then tethered, then free flight.
- [ ] Document which end-state requirements each K26 experiment can and cannot validate.

## Phase 4 — End-state architecture trade studies
- [ ] Compare candidate compute partitions and specialized execution resources.
- [ ] Compare local versus shared memory and alternative data-movement topologies.
- [ ] Compare shared, grouped, and dedicated service resources under realistic workload envelopes.
- [ ] Evaluate throughput together with worst-case latency, jitter, fairness, power, thermal limits, and fault containment.
- [ ] Retain evidence and rejected alternatives in architecture decision records.

## Phase 5 — Independent safety-case research
- [ ] Identify applicable aviation system safety and software/hardware assurance standards.
- [ ] Perform preliminary hazard analysis with qualified aerospace safety specialists.
- [ ] Analyze common-cause failures, independent power/computing domains, and sensor/actuator redundancy.
- [ ] Define verification evidence and certification pathway before flight-related integration.

## Release gate

No phase transition is automatic. Each phase requires documented evidence and review. Passing offline tests or running on K26 does not establish flightworthiness, certification, or suitability for passenger-carrying use.
