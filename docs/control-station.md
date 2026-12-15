# FSCP Control Station — UI Architecture

## Purpose

The MAUI application is the operator-facing visualization and engineering workstation for offline FSCP architecture research. It is not a flight-control interface and is not connected to a physical aircraft.

## Navigation

- Flight: synthetic attitude and navigation-state display, session status, and local simulation controls.
- Sensors: sample freshness, source validity and fault-injection state.
- Propulsion: synthetic reported RPM feedback only; no actuator commands or ESC protocol.
- Compute: illustrative resource metrics and architecture partition health.
- Mission: read-only example route and validation placeholders.
- Recorder: current-session in-memory event list.

## Runtime boundary

The current telemetry service produces local synthetic telemetry at a 4 Hz update cadence. Views consume immutable snapshot values. The service has no network, serial, GPIO, hardware, ESC or actuator dependencies.

Future simulator integration should use versioned, read-only telemetry contracts. The MAUI UI must not own real-time scheduling, safety decisions, control laws or actuator authority. Any future hardware adapter must remain telemetry-only until a separate safety review explicitly changes project scope.

## Fidelity roadmap

1. Replace placeholder telemetry with a read-only adapter to the offline Python architecture model.
2. Add deterministic scenario selection, fault-injection controls and repeatable playback.
3. Add persistent event traces with source timestamps and sequence metadata.
4. Add a 3D vehicle/environment view backed by the same simulation clock.
5. Add hardware diagnostic telemetry only after the K26 interface contract and safety review exist.

## Display integrity

Every placeholder metric must be visibly identified as synthetic or illustrative. Missing or stale telemetry must render as unknown/degraded, never as healthy. No UI element may imply that synthetic RPM is a commanded motor speed or that mission preview has been dispatched.
