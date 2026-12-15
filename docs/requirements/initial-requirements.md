# Initial Architecture Requirements

Preliminary requirements for offline architecture work only. These are not aircraft-level safety requirements and do not prove a design safe for flight. IDs are stable for traceability.

## Functional

| ID | Requirement | Verification |
|---|---|---|
| FSCP-F-001 | Operator intent shall have no direct path to the protected output boundary. | Architecture review and negative-path test |
| FSCP-F-002 | Every intent request shall receive an explicit accept, constrain, reject, or degraded-response decision. | Simulation test |
| FSCP-F-003 | Every decision shall include a reason code and source-state reference. | Interface/schema test |
| FSCP-F-004 | Consumers shall distinguish valid, degraded, stale, missing, and invalid data. | Unit/fault-injection tests |
| FSCP-F-005 | The safety supervisor shall monitor critical partition health and deadlines independently. | Architecture review and fault injection |
| FSCP-F-006 | The mock output boundary shall reject unauthorized, stale, malformed, or invalid decisions. | Negative-path tests |
| FSCP-F-007 | Linux and external communications shall not be required for defined local behavior of the critical real-time partition. | Dependency/fault review |

## Real-time and determinism

| ID | Requirement | Verification |
|---|---|---|
| FSCP-RT-001 | Every critical stage shall have an allocated deadline before hardware implementation. | Timing-budget review |
| FSCP-RT-002 | Timing evidence shall report worst-case observed latency and jitter, not averages alone. | Benchmark report |
| FSCP-RT-003 | Queue overflow, backpressure, and missed deadlines shall be observable and testable. | Stress/fault-injection tests |
| FSCP-RT-004 | Critical data paths shall have bounded memory and queue behavior. | Static analysis/stress tests |
| FSCP-RT-005 | Timing results shall identify clock rate, toolchain, build configuration, and test conditions. | Reproducibility review |

## Safety and fault handling

| ID | Requirement | Verification |
|---|---|---|
| FSCP-S-001 | Unknown or invalid state shall never be silently treated as healthy. | Property-based/negative-path tests |
| FSCP-S-002 | A governor fault shall be detectable by an independent supervisory mechanism. | Fault injection and safety analysis |
| FSCP-S-003 | Fault response shall be defined per fault class; no universal fallback is assumed. | Safety review |
| FSCP-S-004 | Lockstep shall not be credited as independent computer redundancy. | Architecture review |
| FSCP-S-005 | The prototype shall have no physical actuator output path. | Repository/hardware interface review |
| FSCP-S-006 | No simulation result shall be described as flightworthiness or certification evidence. | Documentation review |

## Engineering process

| ID | Requirement | Verification |
|---|---|---|
| FSCP-E-001 | Every implementation change shall reference requirements or a research question. | PR review |
| FSCP-E-002 | Every test run shall record command, version, environment, and result. | CI/test report |
| FSCP-E-003 | Failed experiments and superseded decisions shall be retained. | Repository review |
| FSCP-E-004 | Architecture changes shall be recorded as decision records. | Documentation review |

## Not yet allocated

No numeric control-loop rate, sensor sampling rate, latency target, WCET budget, or fault-response time is allocated. These require aircraft-level hazard analysis, sensor/board selection, and a validated timing model; they must not be guessed from headline clock rates.
