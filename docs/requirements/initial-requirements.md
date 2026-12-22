# Initial Architecture Requirements

Preliminary requirements for architecture research and offline simulation only. These are not aircraft-level safety requirements and do not prove a design safe for flight. IDs are stable for traceability. K26 is a prototype platform; requirements describe the intended FSCP architecture unless explicitly marked prototype-specific.

## Change log

- 2026-12-21 (owner decisions): FSCP-S-005 revised for onboard ESCs; S-008, S-009, S-010 added (ADR 0007). F-011 added (up to 8 motors). F-012 and F-013 added for ArduPilot (ADR 0008), then revised the same day: the FPGA flies the vehicle (ADR 0010). S-011 and F-014 added (stable flight and obstacle avoidance in the FPGA); S-008 clarified. S-012 added: no crewed use of this design (ADR 0011, owner's two-person intent). SYS-010 to SYS-013 added for the crewed triple-lane architecture (ADR 0012, owner chose the crewed redesign). See `docs/decisions/README.md`.
- 2026-12-22 (owner decision, ADR 0013): the subscale uncrewed vehicle is built first. SYS-010 to SYS-013 stay in force for the later crewed stage. No requirement text changed.
- 2026-12-22 (owner): F-011 configurations confirmed as 4, 6 or 8 motors. Single-motor-failure tolerance per layout is recorded as S-011 coverage (quad: none). First build: 8 motors (ADR 0013).
- 2026-12-22 (owner: "if the radio link drops it should continue its mission as planned ... if it never comes back it finishes its mission and returns home"): F-015 and S-013 added. Later the same day the owner added backup pilot control over 915 MHz (F-015: link loss means both links lost) and set the maximum altitude to 400 ft above takeoff, raised only by a valid waiver entered in the app (S-013). Ground elevation data added: the ceiling follows the lowest nearby ground, and mission legs, "fly here" and the return keep a 30 m clearance above the highest ground (S-013).
- 2026-12-22 (owner cost cuts): the first flights have no radar pods, so "no obstacle sensors fitted" is an explicit, visible configuration (F-014 applies again when the pods are fitted). No requirement text changed.

## System-level goals

| ID | Requirement | Verification |
|---|---|---|
| FSCP-SYS-001 | The system shall acquire and process multiple data sources with explicit source identity and time metadata. | Interface and simulation tests |
| FSCP-SYS-002 | The system shall provide consumers with coherent state-data snapshots and explicit validity, freshness, provenance, and uncertainty status. | Contract/property tests |
| FSCP-SYS-003 | Operator intent shall not have a direct or bypass path to the protected output-authority boundary. | Architecture review and negative-path test |
| FSCP-SYS-004 | The architecture shall include dedicated real-time compute resources for the stability/control function, distinct from noncritical mission/UI services. | Partition review and abstract resource model |
| FSCP-SYS-005 | The architecture shall include safety supervision capable of detecting critical partition health and deadline failures using independently justified evidence. | Fault-injection model and independence review |
| FSCP-SYS-006 | The architecture shall define bounded data movement, memory ownership, queue capacity, and overload behavior for each critical path. | Resource model and stress tests |
| FSCP-SYS-007 | The eventual system architecture shall identify required independent computing, clock/reset, power, and data domains through safety analysis. | Fault-containment and common-cause review |
| FSCP-SYS-008 | The final physical processor count shall remain open until functional workloads, timing, resource, power/thermal, and independence evidence justify an allocation. | Architecture trade-study review |
| FSCP-SYS-009 | Operator stick, throttle, and mission inputs shall be treated as intent requests subject to non-bypassable safety governance. | Interface review and negative-path simulation |
| FSCP-SYS-010 | *(Added 2026-12-21, owner decision, ADR 0012.)* The crewed vehicle shall have at least three independent flight-control lanes. Each lane shall be capable of controlled flight on its own, with independent sensors, power, clock and reset, and with cross-lane monitoring and voting at the actuators. | Architecture review, PSSA, lane-failure injection |
| FSCP-SYS-011 | *(Added 2026-12-21, ADR 0012.)* Crewed propulsion and power shall keep controlled flight after the loss of any single motor, coaxial pair, ESC or power bus. | Simulation, PSSA, ground and tethered tests |
| FSCP-SYS-012 | *(Added 2026-12-21, ADR 0012.)* The crewed vehicle shall have a whole-aircraft recovery system that is independent of the flight-control lanes, with its deployment envelope (including the low-altitude gap) addressed by hazard analysis. | Hazard analysis, system test |
| FSCP-SYS-013 | *(Added 2026-12-21, ADR 0012.)* An FHA, PSSA and SSA, with a development assurance level per function, shall be completed before any crewed flight. | Safety assessment review |

## Functional

| ID | Requirement | Verification |
|---|---|---|
| FSCP-F-001 | Operator intent shall have no direct path to the protected output boundary. | Architecture review and negative-path test |
| FSCP-F-002 | Every intent request shall receive an explicit accept, constrain, reject, or unavailable/degraded decision. | Simulation test |
| FSCP-F-003 | Every decision shall include a reason code and source-state reference. | Interface/schema test |
| FSCP-F-004 | Consumers shall distinguish valid, degraded, stale, missing, contradictory, and invalid data. | Unit/fault-injection tests |
| FSCP-F-005 | The safety supervisor shall monitor critical partition health and deadlines independently to the extent justified by the architecture. | Architecture review and fault injection |
| FSCP-F-006 | The mock output boundary shall reject unauthorized, stale, malformed, or invalid decisions. | Negative-path tests |
| FSCP-F-007 | Linux and external communications shall not be required for defined local behavior of the critical real-time partition. | Dependency/fault review |
| FSCP-F-008 | The control station shall distinguish raw operator input, governed intent, downstream computation, output authorization, and reported feedback. | UI contract and replay tests |
| FSCP-F-009 | No operator mode or override shall bypass the safety governor or disable required stability protections. | Architecture review and negative-path tests |
| FSCP-F-010 | External weather data shall be advisory, timestamped, source-attributed, and nonessential to local critical functions. | Adapter contract and disconnect/staleness tests |
| FSCP-F-011 | *(Added 2026-12-21, owner decision.)* The custom carrier and output-authority boundary shall support up to 8 motor (ESC) outputs. The motor count and layout (e.g. quad, hex, octo, coaxial X8) shall be a validated configuration parameter. An unknown, inconsistent or unvalidated layout shall leave all outputs in the safe motors-off state (FSCP-S-008). Mixing is performed in the PL (FSCP-F-012, ADR 0010). | Configuration validation tests, negative-path tests, hardware interface review |
| FSCP-F-012 | *(Revised 2026-12-21, owner decision, ADR 0010; supersedes the ADR 0008 text.)* Flight control (state estimation, rate/attitude/altitude/velocity/position control and motor mixing for up to 8 motors) shall run in the FPGA PL, independent of Linux and the application processors. Gains, limits and rates shall be vehicle parameters, not fixed in the design. *(Previous text: control laws from an integrated ArduPilot.)* | Python reference model, golden vectors, simulation against a vehicle dynamics model, formal properties |
| FSCP-F-013 | *(Revised 2026-12-21, ADR 0010.)* PL motor commands shall reach the ESCs only through the output-authority boundary, while armed by the hardware interlock and with a valid layout. Operator, ground-station and A53 mission inputs shall be setpoint requests evaluated by the governor before the PL controllers act. In flight, a sensor degradation or rejected request shall lead to a defined per-fault-class response (hold level, brake to hover, or land) rather than motors-off (FSCP-S-003). | Negative-path tests, fault injection, hazard analysis |
| FSCP-F-014 | *(Added 2026-12-21, ADR 0010.)* The PL shall read the radar and range sensors directly (no Linux dependency) and shall limit commanded velocity toward detected obstacles, braking or avoiding when the configured minimum distance would be violated. | Simulation with obstacle scenarios, fault injection |
| FSCP-F-015 | *(Added 2026-12-22, owner decision.)* The PL shall fly a pre-loaded mission of up to 64 waypoints. The mission shall be loaded only while disarmed, validated as a whole against the envelope (rejected, never silently changed), and locked while armed.  There may be two pilot links: the primary, and a 915 MHz backup that takes control when the primary is lost or on its take-over switch. "Link lost" means both links are lost. If the RC link is lost, the vehicle shall keep flying the mission, accept the pilot again if the link returns, and if the link has not returned when the mission ends, return home and land. If the link is lost during manual flight with no mission left, it shall return home. Pilot requests shall be rejected while the link is lost. It shall not arm without a valid RC link. Only a received RC kill command shall cut the motors (in hardware). | Simulation (link loss, return, takeover), RTL tests, flight test |
| FSCP-F-016 | Environmental-awareness observations shall carry source, timestamp, confidence, and uncertainty; stale, invalid, future-dated, or low-confidence observations shall be reported unavailable rather than clear. | Unit and fault-injection tests |
| FSCP-F-017 | Unknown object categories shall remain eligible for conservative separation-risk assessment and shall never be assumed safe solely because classification is incomplete. | Scenario tests and architecture review |
| FSCP-F-018 | Outputs of the environmental-awareness model (`src/fscp/environmental_awareness.py`) shall be advisory risk labels only, with no direct path to flight-control or actuator outputs. Obstacle avoidance in the flight controller (F-014) is separate and does not use them. | Interface and negative-path architecture tests |

## Real-time, memory, and determinism

| ID | Requirement | Verification |
|---|---|---|
| FSCP-RT-001 | Every critical stage shall have an allocated deadline before hardware implementation. | Timing-budget review |
| FSCP-RT-002 | Timing evidence shall report worst-case observed latency and jitter, not averages alone. | Benchmark report |
| FSCP-RT-003 | Queue overflow, backpressure, and missed deadlines shall be observable and testable. | Stress/fault-injection tests |
| FSCP-RT-004 | Critical data paths shall have bounded memory and queue behavior. | Static analysis/stress tests |
| FSCP-RT-005 | Timing results shall identify clock rate, toolchain, build configuration, and test conditions. | Reproducibility review |
| FSCP-RT-006 | Memory and interconnect contention shall be represented in architecture trade studies before numeric timing claims are made. | Simulation/model review |
| FSCP-RT-007 | Critical data placement shall distinguish local on-chip storage from shared/external memory and document ownership and access bounds. | Architecture and resource review |

## Safety and fault handling

| ID | Requirement | Verification |
|---|---|---|
| FSCP-S-001 | Unknown or invalid state shall never be silently treated as healthy. | Property-based/negative-path tests |
| FSCP-S-002 | A governor fault shall be detectable by a supervisory mechanism whose independence limitations are documented. | Fault injection and safety analysis |
| FSCP-S-003 | Fault response shall be defined per fault class; no universal fallback is assumed. | Safety review |
| FSCP-S-004 | Lockstep shall not be credited as independent computer redundancy. | Architecture review |
| FSCP-S-005 | *(Revised 2026-12-21, owner decision, ADR 0007.)* Physical actuator outputs (onboard ESCs on the custom carrier) shall be driven **only** from the protected output-authority boundary, i.e. only by governor ACCEPT/CONSTRAIN decisions. No operator, software register, or debug path may drive them directly. *(Previous text: "The K26 prototype shall have no physical actuator output path.")* | Architecture review, negative-path tests, hardware interface review |
| FSCP-S-008 | *(Clarified 2026-12-21, ADR 0010: in flight, faults other than loss of the FPGA are handled by F-013's per-fault-class response.)* Actuator outputs shall default to a defined safe (motors-off) state on reset, unconfigured FPGA, supervisor fault, stale authority, or loss of the output boundary's refresh, enforced in hardware independent of software. | Fault injection, power-up/reset bench test |
| FSCP-S-009 | ESC power shall require a separate hardware arming interlock and an emergency power-cut path that do not depend on the FPGA, the processors, or software. | Hardware review, bench test |
| FSCP-S-010 | Bench testing of actuator outputs shall follow a documented procedure (props removed, current-limited supply, physical kill switch) until a hazard analysis approves otherwise. | Test procedure review |
| FSCP-S-011 | *(Added 2026-12-21, owner requirement, ADR 0010.)* The FPGA shall maintain stable flight and avoid obstacles detected by the radar and other sensors. The faults it cannot recover from (its own failure, power loss, loss of all IMUs, undetected obstacles, structural or propulsion failure) shall be documented with their mitigations. | Simulation, fault injection, formal properties, hazard analysis |
| FSCP-S-012 | *(Added 2026-12-21, ADR 0011.)* Hardware and software from this repository shall not be used to carry people. Crewed use requires a separate architecture with independent redundant flight-control lanes, fault-tolerant propulsion and power, a whole-aircraft recovery system, a completed safety assessment, and an airworthiness approval. The current K26 single-lane flight controller is a subscale, uncrewed prototype. | Architecture review, configuration control |
| FSCP-S-013 | *(Added 2026-12-22, with F-015.)* With or without the RC link, the PL shall override the mission: RETURN when the battery falls below the measured return cost plus a 20 % reserve; LAND in place below 10 %; RETURN on a geofence breach; HOLD_LEVEL then LAND on GNSS loss (no return without position); obstacle limiting always active. The altitude ceiling shall be 400 ft above takeoff unless a waiver loaded before arming (number, ceiling, validity dates) is valid at GNSS UTC time; the ceiling is fixed for the flight, and arming shall be refused if the mission exceeds it. When a ground elevation table is loaded, the ceiling shall be measured from the lowest nearby ground (with look-ahead and a margin), and mission legs, "fly here" targets and the return shall stay at least the clearance (default 30 m) above the highest nearby ground; a mission that cannot meet both shall be refused. While the link is lost these limits are the only protection, so their parameters shall be reviewed before each mission. | Simulation, parameter review, flight test |
| FSCP-S-006 | No simulation result shall be described as flightworthiness or certification evidence. | Documentation review |
| FSCP-S-007 | Common-cause and shared-resource failure modes shall be explicitly considered when claiming partition independence. | Safety architecture review |

## K26 prototype constraints

| ID | Requirement | Verification |
|---|---|---|
| FSCP-PROT-001 | K26-specific implementation choices shall be documented as prototype mappings, not silently promoted to end-state chip requirements. | Design review |
| FSCP-PROT-002 | K26 processor, memory, interconnect, and I/O limitations shall be recorded when interpreting prototype results. | Platform review |
| FSCP-PROT-003 | K26 prototype evidence shall state which end-state requirement it informs and which it cannot validate. | Experiment report review |

## Engineering process

| ID | Requirement | Verification |
|---|---|---|
| FSCP-E-001 | Every implementation change shall reference requirements or a research question. | PR review |
| FSCP-E-002 | Every test run shall record command, version, environment, and result. | CI/test report |
| FSCP-E-003 | Failed experiments and superseded decisions shall be retained. | Repository review |
| FSCP-E-004 | Architecture changes shall be recorded as decision records. | Documentation review |

## Not yet allocated

No numeric control-loop rate, sensor sampling rate, latency target, worst-case execution-time budget, memory bandwidth target, or fault-response time is allocated. These require aircraft-level hazard analysis, sensor/data requirements, and validated timing/resource models; they must not be guessed from headline clock rates or synthetic simulation results.
