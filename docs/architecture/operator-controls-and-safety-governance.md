# Operator Controls and Safety Governance Architecture

**Status:** End-state architecture definition for research and offline simulation. Not an aircraft control implementation.

## 1. Authority model

The operator has meaningful control authority over mission selection and requested vehicle behavior, but does not have authority to bypass stability, validated operating limits, or the safety governor.

- The operator expresses intent through a flight stick, throttle, mode controls, and mission interface.
- The intent gateway validates input identity, range, freshness, mode, and plausibility.
- The safety governor evaluates each request against a separately controlled policy and a coherent, valid aircraft-state reference.
- The governor returns an explicit decision: `accept`, `constrain`, `reject`, or `unavailable/degraded`.
- A dedicated stability/control partition consumes only authorized intent and valid state.
- An independent supervisor monitors critical data, execution health, deadlines, and the authorization boundary.
- The protected output boundary accepts only authorized, fresh, integrity-checked internal decisions. There is no direct operator-to-actuator path.

A pilot's emergency or override control may request a different *mode* or mission response, but it must not disable stability protection, remove hard safety constraints, or bypass supervision. Any future emergency-mode behavior requires a separately justified hazard analysis and verification.

## 2. Functional processing domains

Processor count is intentionally undecided. The architecture is defined by functional and assurance boundaries first; physical implementation may combine or split domains based on measured workloads, worst-case timing, fault containment, power, thermal, and independence requirements.

1. **Sensor acquisition and validation** — source identity, timestamping, integrity, sequence, freshness, calibration/configuration identity, bounded buffering, and disagreement reporting.
2. **State estimation and confidence** — coherent state snapshots with provenance, uncertainty, validity, and explicit unavailable/contradictory states.
3. **Operator-intent gateway** — captures stick/throttle and mission requests; validates format, bounds, mode, rate, and freshness; never emits actuator commands.
4. **Safety governance** — evaluates intent against versioned constraints and current state; produces accept/constrain/reject/degraded decisions with reason codes and traceable references.
5. **Stability/control compute** — dedicated real-time partition in the end-state architecture; accepts only governed requests and valid state. This repository phase models its interface and resource needs, not operational flight-control laws.
6. **Mission and trajectory management** — follows the approved mission intent, monitors route progress, and proposes changes when environment or constraints change. It cannot weaken the safety policy.
7. **Propulsion/vehicle health monitoring** — consumes reported actuator, propulsion, energy, and vehicle feedback; reports mismatch and health state.
8. **Independent safety supervision** — monitors the critical chain using separately justified evidence and supports defined fault containment and degraded/unavailable transitions.
9. **Data movement and time fabric** — deterministic timestamps, bounded queues, memory ownership, DMA, interconnect arbitration, and criticality-aware resource isolation.
10. **Noncritical services** — display, logging, communications, weather ingestion, diagnostics, and engineering tools; loss must not disable local critical functions.

These are logical domains, not a promise of ten physical processors. A dedicated hardware engine, real-time core, programmable-logic block, or software partition may implement a domain. Independence claims require evidence about common clocks, reset, power, memory, interconnect, toolchain, and shared dependencies.

## 3. Control-interface contract

The flight stick and throttle are **request devices**. The interface shall expose:
- raw operator input, with timestamp and source identity;
- normalized request and selected mode;
- input validity and freshness;
- governed request;
- decision category and reason code;
- active constraints and any limiting indication;
- downstream partition health and deadline status;
- a clear indication when the system is unable to authorize a request.

The UI must never imply that a displayed request has been accepted merely because the operator moved a control. It must distinguish requested, governed, computed, and physically reported values.

The offline UI may demonstrate normalized control requests and abstract policy outcomes using clearly labelled illustrative fixtures. Such fixtures are not real vehicle limits and must not be presented as safe operating limits.

## 4. Environment and mission adaptation

Onboard sensors are the primary source for immediate vehicle state. External weather and route services are advisory inputs with source, observation/forecast type, timestamp, age, coverage, and confidence metadata. Loss or staleness of external connectivity must not disable local safety functions.

The mission manager may propose route or trajectory changes when weather, route restrictions, vehicle health, or mission progress changes. The safety governor independently evaluates those proposals. Weather services must not directly drive stability or propulsion outputs.

## 5. Degraded operation and fault handling

There is no universal fallback action. The response to sensor disagreement, loss of state confidence, compute deadline miss, supervisor fault, actuator mismatch, communication loss, or environmental-data loss must be defined by hazard analysis for the eventual vehicle. In the offline model, these conditions produce explicit unavailable/degraded states and recorded events; no flight maneuver is prescribed.

## 6. Verification obligations

- Negative-path tests prove there is no direct operator-intent-to-output route.
- Property tests prove governed requests remain within the *configured simulation fixture* bounds.
- Fault injection covers stale/missing/disagreeing sensors, malformed input, stuck controls, rate anomalies, deadline misses, queue overflow, supervisor faults, and output-boundary rejection.
- Deterministic replay preserves raw input, governed decision, reason, source-state reference, and model/policy version.
- Cross-language golden vectors compare Python and C# contract behavior.
- Timing/resource models report worst-case observed latency and jitter under contention; averages alone are insufficient.
- Independent safety analysis is required before any claim of aircraft safety, operational authority, or flight use.

## 7. Explicit scope boundary

This document does not define aircraft-specific control laws, numeric flight envelopes, stick sensitivity, throttle curves, motor mixing, actuator protocols, emergency maneuvers, or certified fallback behavior. Those require aircraft-level requirements, validated dynamics, hazard analysis, qualified engineering, and an appropriate assurance/certification process. The current project remains non-actuating research and simulation.
