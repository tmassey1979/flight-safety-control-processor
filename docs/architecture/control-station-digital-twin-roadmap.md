# Control Station Digital Twin and Live Data Roadmap

## Goal

The control station app (Avalonia, ADR 0014) is the engineering and operator-facing view of one FSCP system. It should work against interchangeable backends without changing the UI's semantic model:

- **Software digital twin:** deterministic software implementation of the architecture contracts and resource model.
- **K26 hardware-in-the-loop:** prototype hardware executes selected architecture functions; a bench simulator supplies test inputs and captures outputs.
- **Future physical FSCP:** hardware telemetry and authenticated requests through a versioned, permissioned interface.

The application must always display which backend is active. Simulated, replayed, bench-hardware, and physical-hardware data must never be silently mixed.

## Shared data model

Every sample and decision should carry source identity, source type, sequence, acquisition timestamp, receive timestamp, units, validity, freshness, integrity, configuration/model version, and provenance. Commands and operator requests additionally carry an idempotent request ID, authorization context, expiry/deadline, requested mode, and decision correlation ID.

The UI distinguishes:
1. operator raw input;
2. normalized intent request;
3. safety-governed intent;
4. stability/control partition result;
5. protected-boundary authorization result;
6. reported vehicle/propulsion feedback.

## Control-station pages

- **Flight deck:** state, mission progress, current operating mode, active constraints, health, and data provenance.
- **Pilot controls:** simulated stick axes, throttle request, mode selection, requested-versus-governed display, limiting/rejection reason, and deadman/input freshness visualization. Inputs are simulation-only until a separately reviewed hardware interface exists.
- **Sensors:** source health, timestamps, age, sequence, calibration identity, queue state, disagreement and injected faults.
- **Safety:** policy/model version, decision trace, active constraints, supervisor status, deadline and fault history.
- **Compute fabric:** logical processing domains, processor/engine assignment, scheduling, utilization, queue depth, memory/DMA/interconnect traffic, latency and jitter.
- **Mission/environment:** route preview, mission progress, weather observations/forecasts with source and age, and advisory route/environment warnings.
- **Propulsion/vehicle health:** feedback-only values, command/feedback correlation, discrepancy and sensor provenance. No physical output controls in the research phase.
- **Recorder/replay:** synchronized raw inputs, decisions, faults, resource events, weather snapshots, and deterministic replay.

## Weather and external data

Weather adapters are noncritical, read-only data sources. They preserve provider, station/location, observation versus forecast, valid time, retrieval time, age, units, and quality. Weather information may inform mission/trajectory proposals, but cannot bypass onboard sensing or safety governance. The simulator must include stale, missing, contradictory, and disconnected weather scenarios.

## Backend boundary

Define a versioned transport-neutral contract first. Candidate transports can be evaluated for the actual K26 and eventual chip: local in-process adapter for simulation, then a bounded authenticated bench link for K26. Physical interfaces and protocols are not selected until hardware requirements and threat analysis exist.

A hardware adapter must be read-only/diagnostic by default. Any future command channel requires explicit authorization, anti-replay protection, command expiry, health gating, independent output protection, and a separately approved safety case. Do not expose a generic remote motor-command API.

## Implementation sequence

1. Formalize domain contracts and requirements.
2. Extend deterministic simulation with operator request, governance, fault injection, decision trace, and replay.
3. Add pilot-controls and safety-trace pages against the simulator adapter.
4. Connect the Python resource model to the same scenario and telemetry vocabulary.
5. Add cross-language golden-vector tests and model-versioned recordings.
6. Add a weather adapter and route/environment advisory model, with no critical-path dependency.
7. Define the K26 bench protocol and hardware-in-the-loop test harness.
8. Implement K26 prototype telemetry and verify transport, timing, fault behavior, and resource measurements.
9. Reassess final chip partitioning from measured workload and assurance evidence.

## Non-goals and safety boundary

No aircraft-specific control law, numeric flight envelope, motor mixing, ESC command, actuator driver, live aircraft radio protocol, or passenger-aircraft deployment is implemented by this roadmap. The digital twin is not a substitute for hardware verification, aircraft dynamics validation, hazard analysis, independent review, or certification.
