# FSCP System Architecture — End-State Concept

**Status:** Preliminary architecture target; requirements and safety analysis remain incomplete.

## 1. Purpose and authority

FSCP is intended to become a purpose-built computing system for flight-safety governance and real-time stability/control computing. It receives aircraft data, determines whether that data is trustworthy and time-coherent, evaluates operator intent against independently specified constraints, supports dedicated real-time compute functions, and supervises the health of the critical computing chain.

**Core authority principle: the operator requests; the safety-governed system determines what is permissible.**

This document defines architectural boundaries, not flight-control laws, gains, motor mixing, actuator commands, or flight-ready implementation details.

Three authorities are separated:
1. **Intent source:** operator or mission computer proposes a desired outcome.
2. **Primary real-time compute authority:** processes only authorized intent and valid state information within its assigned function.
3. **Safety authority:** independently monitors data validity, execution health, deadlines, and authorization. Its ability to inhibit or request a separately engineered response must be supported by fault analysis.

No operator, Linux process, mission planner, or communications link has a direct path to the protected output-authority boundary.

## 2. End-state functional partitions

### Sensor acquisition and validation fabric
- Accept multiple independent data sources through defined interfaces.
- Capture source identity, acquisition time, sequence, integrity, and clock-domain metadata.
- Detect malformed, stale, missing, duplicate, out-of-order, or inconsistent inputs.
- Provide bounded buffering and explicit overflow/backpressure status.
- Keep acquisition integrity separate from interpretation of aircraft state.
- Support inertial, GNSS, pressure/air-data, magnetic, propulsion-feedback, and energy-monitoring source classes.
- Keep high-bandwidth camera, LiDAR, and radar ingress isolated from critical sensor traffic.

### Time and data fabric
- Maintain traceable time relationships among source data and derived records.
- Provide bounded queues, controlled data movement, and explicit ownership.
- Avoid hidden unbounded buffering and unmeasured shared-resource dependencies.
- Support analysis of local memory, shared memory, DMA, and interconnect contention.
- Represent radio command-and-control, telemetry, and video as distinct traffic classes.

### State-data and estimation services
- Consume validated measurements and publish coherent, time-consistent state snapshots.
- Carry validity, freshness, provenance, confidence/uncertainty, and disagreement status.
- Represent unavailable or contradictory state explicitly; never silently substitute plausible values.
- Keep the interface independent of a particular processor implementation.

### Command safety governor
- Receive operator/mission intent and a validated state reference.
- Apply an independently specified, versioned policy.
- Produce explicit accept, constrain, reject, or unavailable/degraded outcomes with reason codes.
- Have no bypass path to the protected output-authority boundary.

### Dedicated stability/control compute partition
- Is a first-class end-state subsystem, not merely a pass-through or optional software task.
- Receives only authorized intent and valid, coherent state information.
- Has explicitly allocated compute, memory, data-path, and timing resources.
- Is separated from noncritical mission/UI workloads.
- Is monitored by safety supervision.
- In this project phase, only its architecture, interfaces, abstract resource requirements, and offline verification models are in scope; operational aircraft control laws and actuator-driving implementation are not.

### Independent safety supervisor
- Monitors critical partition health, data validity/age, deadlines, resource faults, and authorization state.
- Uses independent evidence where practicable and documents residual common-cause dependencies.
- Must not simply trust the component it supervises.
- Supports fault detection, containment, and defined degraded/unavailable transitions derived from future safety analysis.
- A watchdog alone is not an adequate safety architecture.

### Mission, operator interface, communications, and logging
- Provide noncritical planning, display, communications, diagnostics, and recordkeeping.
- Must not become a prerequisite for defined local critical behavior.
- Must not be able to bypass safety governance.
- Separate authenticated command-and-control from best-effort telemetry and high-bandwidth video.
- Ensure radio/video loss and congestion cannot silently block local critical functions.

### Protected output-authority boundary
The conceptual boundary between verified internal decisions and any eventual external control interface. It requires explicit authorization, freshness, integrity, and validity checks. The current simulator uses a mock sink that records or rejects abstract decisions only. No hardware output drivers, motor/ESC protocols, or live actuator interfaces are in scope.

## 3. Vehicle sensor and external interface architecture

The detailed preliminary interface taxonomy is maintained in [Vehicle Sensor and External Interface Architecture](vehicle-sensor-and-interface-architecture.md).

Logical inputs include:
- inertial measurements, GNSS and time/integrity status;
- pressure and air-data measurements, plus magnetic reference where required;
- LiDAR, radar, and camera data through a separate high-bandwidth perception plane;
- per-unit reported propulsion speed and health feedback;
- battery/energy-system monitoring;
- authenticated operator intent through a gateway.

Logical external traffic is separated into command-and-control, telemetry, and video. These networks have distinct authorization, freshness, bandwidth, fault-containment, and loss semantics. No external radio, video, ground station, cloud service, or mission computer is a prerequisite for defined local safety behavior.

The architecture defines logical ports, not connector pinouts. Physical pin assignments, voltages, termination, cable harnesses, and actuator interfaces are not selected in this phase.

## 4. End-state compute and memory design principles

The final processor mix is intentionally **not fixed to K26**. Trade studies may include programmable logic, dedicated execution engines, general-purpose real-time processors, local memories, shared memories, DMA/data-movement engines, and independent supervisory resources.

Design principles:
- Parallelize independent acquisition and computation where it improves bounded response.
- Place frequently used critical data close to its consuming execution resource when capacity and integrity requirements permit.
- Make data ownership, coherence, arbitration, queue capacity, and backpressure explicit.
- Avoid making critical timing depend on uncontrolled shared DDR or Linux activity.
- Evaluate throughput together with worst-case latency, jitter, fairness, fault containment, power, thermal limits, and resource cost.
- Dynamic resource allocation, if used, must not make critical execution timing or safety authority unpredictable.

## 5. Prototype platform boundary: AMD Kria K26

K26 is a development instrument for selected experiments, not the end-state chip definition.

| K26 resource | Prototype use | What it does not prove |
|---|---|---|
| FPGA fabric | Parallel ingress, timestamping, bounded data movement, monitoring experiments | Final custom compute topology or inherent hardware safety |
| Cortex-R5F pair | Selected real-time supervisory-service experiments | Independent computers or independent power domains |
| Cortex-A53/Linux | UI, mission-level tools, communications, diagnostics, development | Suitability for critical-path scheduling |
| BRAM/UltraRAM | Local bounded-buffer and data-placement experiments | Final memory capacity/organization |
| External DDR4 | Shared-memory contention and fault-assumption experiments | ECC protection or deterministic latency |

The K26 partition is a prototype mapping only. Its existing cores, memory, interconnect, I/O, and board limits must not dictate the eventual chip's compute architecture.

## 6. Data-flow contracts

Messages should carry, as applicable: source/channel ID, sequence number and reset epoch, acquisition timestamp and clock domain, schema/version, payload length, validity/quality flags, integrity status, freshness limit, measurement units, and calibration/configuration identity. Derived state records additionally identify contributing sources and uncertainty/provenance. Consumers define behavior for stale, missing, contradictory, malformed, or out-of-order data.

High-bandwidth payloads may use descriptors and bounded buffers rather than copying full frames through critical paths. Ownership and buffer lifetime must be explicit.

## 7. Real-time and resource evidence

Measure end-to-end data age, worst-case execution time, worst-case response latency, jitter, deadline misses, queue occupancy, backpressure, memory/interconnect contention, data-movement overhead, fault-detection/containment latency, resource utilization, and power/thermal behavior under specified test conditions.

Do not invent numeric deadlines, bandwidth targets, or control-loop frequencies before aircraft-level requirements and validated workload assumptions exist. Synthetic models are for comparative reasoning, not hardware guarantees.

## 8. Fault classes

Model sensor loss/drift/staleness/disagreement; timestamp and clock faults; invalid or incoherent estimates; command-source corruption or communication loss; missed deadlines and processor lockup; memory/interconnect errors; resource starvation; supervisor disagreement; reset/power faults; and output-boundary authorization failures. Response depends on safety analysis; no universal fallback is assumed.

## 9. Current-phase non-goals

- Real aircraft control laws or tuning.
- Motor allocation/mixing or ESC command generation.
- Live actuator interfaces.
- Flight testing or passenger-carrying use.
- Claims of crash prevention, flightworthiness, or certification.
- Treating K26 lockstep or one K26 module as complete independent system redundancy.

## 10. Open architecture questions

1. What aircraft-level functions and hazards allocate requirements to FSCP?
2. What source types, update characteristics, independence classes, and failure modes must be represented?
3. What compute workloads and deadline classes belong in the dedicated stability/control partition?
4. Which data must be local to execution engines, and which can safely use shared memory?
5. What interconnect and DMA architecture best balances throughput, bounded latency, and fault isolation?
6. What independent computing, clock/reset, power, and data domains are required?
7. Which K26 experiments can meaningfully reduce uncertainty about each end-state decision?
8. What vehicle-specific sensor set, interface bandwidth, timing, environmental, and independence requirements are needed?
9. What are the command-and-control, telemetry, and video link availability and cybersecurity requirements?
