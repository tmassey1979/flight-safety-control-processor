# Vehicle Sensor and External Interface Architecture

**Status:** Preliminary interface architecture for requirements development and non-actuating prototype work. No aircraft wiring, connector pin assignment, control law, or actuator interface is defined here.

## 1. Purpose and boundary

This document defines classes of data that an eventual vehicle installation may exchange with FSCP. It separates critical measurement acquisition from mission computing, operator communications, payload video, and propulsion feedback.

The K26 prototype may exercise simulated or electrically isolated bench interfaces. It must not be connected to aircraft actuators. All external output behavior remains represented by a mock sink.

## 2. Logical interface groups

| Group | Direction relative to FSCP | Data classes | Architectural treatment |
|---|---|---|---|
| Inertial sensing | Input | Angular-rate, acceleration, sensor temperature, diagnostics | Multiple monitored sources; identity, timestamp, sequence, validity |
| Navigation | Input | GNSS position/velocity/time, receiver integrity and solution status | Separate receiver/antenna paths where justified by independence analysis |
| Pressure and air data | Input | Static/differential pressure, temperature, air-data validity | Independent sensing paths; retain raw and diagnostic status |
| Magnetic reference | Input | Magnetic-field vector and sensor health | Separate from interference sources; expose disagreement |
| Environmental perception | Input | LiDAR ranges/point data, radar detections/tracks, camera frames | Separate high-bandwidth data plane; cannot starve critical ingress |
| Propulsion feedback | Input | Reported rotational speed, current, voltage, temperature, controller status/faults | Feedback and health only; no ESC command generation |
| Energy system | Input | Battery/cell voltage, current, temperature, contactor and BMS status | Independent source identity and fault reporting |
| Operator intent | Input | Authenticated requested outcomes, mode requests, authority state | Untrusted until validated and governed |
| Safety/health status | Internal/output to monitoring | Data validity, deadline, resource, supervisor and fault status | Bounded, traceable diagnostic channel |
| Radio command-and-control | External input/output through gateway | Authenticated command/acknowledgement and link-health metadata | Distinct from video and best-effort telemetry |
| Telemetry | Output to gateway/recorder | State summaries, health, event logs, diagnostics | Best-effort and rate-limited; cannot block critical processing |
| Video | Output to payload/network subsystem | Encoded camera streams and metadata | High-bandwidth, isolated from critical compute and memory paths |
| Protected external authority | Abstract output only | Authorized decision records | Mock sink only; no physical actuator pins or motor protocol |

## 3. Sensor families and candidate selection approach

Do not select parts by headline accuracy alone. Each candidate requires evidence for environmental range, vibration/shock, temperature, supply behavior, timing, diagnostic coverage, interface integrity, lifecycle, traceability, and failure modes.

### Inertial measurement

Evaluate aerospace/industrial IMU modules with documented bias stability, noise, range, temperature behavior, self-test/diagnostics, timestamping, and interface characteristics. Compare independent sources where practical. Avoid treating a low-cost 9-axis hobby module as a safety-qualified inertial source. Potential vendor families to investigate include Analog Devices ADIS inertial modules, Honeywell inertial products, and suppliers with appropriate qualification evidence. This is a research shortlist, not a selected part or approval.

### GNSS

Evaluate multi-constellation, multi-frequency receivers, antenna diversity, interference detection, integrity reporting, time output, and loss/degradation behavior. Candidate families include u-blox ZED series and Unicore UM series. Dual-antenna heading and RTK may be useful for some vehicle requirements, but neither removes jamming, spoofing, blockage, or common-cause risks.

### Pressure and air data

Evaluate independent pressure sensing paths and a dedicated air-data subsystem where required by the aircraft configuration. Placement, plumbing, blockage, icing, calibration, and common-mode environmental failures matter as much as the silicon.

### LiDAR, radar, and cameras

Reserve architecture capacity for all three modalities. LiDAR provides 3D range/geometry but has weather, obscuration, reflectivity, field-of-view, and occlusion limits. Radar provides complementary ranging/detection but has clutter, multipath, resolution, and classification limits. Cameras provide visual context but are affected by lighting, blur, obscuration, and exposure. No single modality is the sole safety sensor; perception availability and confidence must be explicit.

### Propulsion and energy feedback

Model each propulsion unit as a separately identified source of reported speed and health information, plus energy-system measurements. Data are observations, not authority to command the unit. Actual actuator command interfaces remain out of scope.

## 4. Interface technology families

The eventual electrical interface selection follows isolation, fault-containment, timing, bandwidth, environmental, and assurance requirements. These are interface families to evaluate, not a board pinout:

| Technology family | Candidate role | Key design concerns |
|---|---|---|
| SPI | Short local sensor links | Point-to-point isolation, chip-select faults, clock integrity, bounded transfer |
| I2C | Low-rate local configuration/monitoring where appropriate | Shared-bus fault propagation and recovery |
| UART / RS-422 | Receiver and instrument data links | Framing, isolation, line-fault detection, deterministic parsing |
| CAN / CAN-FD | Distributed subsystem status and intent transport where justified | Bus loading, arbitration, bus-off, partitioning, end-to-end integrity |
| Ethernet | Radar/LiDAR, cameras, service and telemetry networks | Switch contention, bandwidth reservation, QoS, link faults, segmentation |
| MIPI CSI-2 or camera SerDes | Camera sensor to image-processing subsystem | Cable length, clocking, EMC, link monitoring, isolation and bandwidth |
| Discrete monitored lines | Independent status/health indications | Defined electrical levels, open/short detection, isolation |

Do not assign connector names, pin numbers, voltages, termination, or cable harnesses until the selected K26 carrier and sensor hardware are known and the electrical/safety design has been reviewed.

## 5. Logical port inventory

Expose logical ports rather than hard-code a connector layout:

- IMU_A, IMU_B, and additional sources as requirements justify.
- GNSS_A, GNSS_B, and time/integrity status.
- AIR_DATA_A, AIR_DATA_B, and pressure-source health.
- MAG_A and other independent heading references if required.
- LIDAR_*, RADAR_*, and CAMERA_* high-bandwidth perception sources.
- PROPULSION_FEEDBACK_<unit> for reported speed and health only.
- ENERGY_MONITOR_* for battery and power-system status.
- OPERATOR_INTENT_* through an authenticated gateway.
- C2_LINK_*, TELEMETRY_*, and VIDEO_* as separate logical networks.
- MOCK_AUTHORITY_SINK for offline tests only.

Each port has a schema, owner, timing class, bandwidth envelope, integrity method, fault-containment domain, and explicit loss/degradation semantics.

## 6. Radio, telemetry, and video separation

Use at least three logical traffic classes:

1. Command-and-control: authenticated, integrity-protected, monitored for freshness and link state.
2. Telemetry: status and diagnostic reporting, buffered/rate-limited, never a blocking dependency for local safety functions.
3. Video/payload: high bandwidth, best effort, isolated from critical acquisition and compute resources.

A radio gateway must not bridge untrusted external traffic directly into the critical data fabric. Authentication, authorization, replay protection, message freshness, resource limits, and segmentation are required design topics. A lost radio link is represented as a known condition; no cloud, cellular, satellite, or ground-station connection is assumed continuously available.

## 7. Data contract

Every acquired record should carry, as applicable: source/channel identity; monotonic sequence number and reset/rollover epoch; acquisition timestamp and clock-domain identity; schema/version and payload length; measurement units and calibration/configuration identity; integrity and diagnostic status; validity, age/freshness, and uncertainty; explicit missing, stale, invalid, contradictory, overflow, or unavailable states.

High-bandwidth payloads may use descriptors and bounded buffers rather than copying full frames through the critical path. Ownership and buffer lifetime must be explicit.

## 8. Prototype versus end-state

K26 is a prototype. First validate logical message contracts, timestamps, bounded ingress, loss reporting, interface isolation assumptions, and synthetic traffic/resource contention. Use development boards or isolated signal generators only under a reviewed bench plan. K26 connector availability must not dictate end-state pin count or interface topology.

## 9. Open decisions

1. Aircraft configuration and operational envelope.
2. Hazard-derived sensor independence and redundancy requirements.
3. Exact sensor models and qualification evidence.
4. Required update rates, latency, jitter, data-age and bandwidth envelopes.
5. Electrical isolation, connector, cable, EMC, grounding and power architecture.
6. Radio regulatory, cybersecurity, range, and availability requirements.
7. Camera count/resolution/frame rate and video retention/transport needs.
8. Propulsion feedback protocol and fault reporting, without defining actuator commands.
9. K26 carrier-specific bench interface mapping after board selection.

## 10. Safety boundary

This document is not a wiring diagram, aircraft interface control document, flight software specification, or certification artifact. It defines no motor/ESC command path, no operational control laws, and no live actuator outputs. All physical interfaces require vehicle-level requirements, hazard analysis, detailed electrical design, verification, and qualified aerospace review.