# FSCP Control Station — UI and simulator architecture

## Purpose

The control station app (Avalonia, one set of screens for phone, desktop and Raspberry Pi; ADR 0014) is a read-only engineering workstation for offline FSCP architecture research. It consumes immutable frames from a local deterministic C# simulator. It is not connected to a physical aircraft.

## Shared simulation clock

The simulator advances on a fixed 250 ms logical step. Each step generates deterministic synthetic source events, applies configured fault scenarios, enqueues accepted samples into bounded per-source queues, drains the queues, assembles a freshness snapshot, evaluates the abstract governor contract and records a frame. All views render the same frame sequence and deterministic fingerprint.

## Modeled pipeline

1. Deterministic source generation for IMU, GNSS and range channels.
2. Per-source bounded FIFO ingress with capacity, depth, high-watermark, accepted count and overflow count.
3. Freshness and missing-source classification.
4. Overall sensor-fabric validity.
5. Abstract fail-closed governor decision with supervisor and deadline checks.
6. Read-only immutable frame delivered to the screens.
7. Bounded in-memory session recording, frame replay and local JSON export.

The C# implementation mirrors the documented Python architecture contracts for cross-platform execution in the app. It does not embed the Python runtime. Cross-language golden-vector parity tests are a planned verification task.

## Fault injection

- IMU sample suppression.
- GNSS sample suppression.
- Range sample suppression.
- Ingress drain hold to force bounded queue overflow.
- Supervisor unhealthy.
- Deadline missed.

Fault injection affects model inputs and abstract status only. It cannot change any physical output.

## Views

- Flight: attitude, navigation display, governor outcome and scenario controls.
- 3D view: schematic projected wireframe model driven by the same recorded attitude frame.
- Sensors: source validity, age, queue depth, capacity, high-watermark and overflow counters.
- Propulsion: synthetic feedback-only values.
- Compute: illustrative, explicitly non-hardware utilization status.
- Chip: live cycle-accurate emulator of the `fscp_core` FPGA fabric (`src/Fscp.ChipEmulator`, checked cycle for cycle against the RTL by `hw/run_sims.sh`). Shows the governor decision and reason, boundary records, per-source validity and queues, supervisor latches, and the AXI4-Lite register map. Fault buttons drop IMU samples, corrupt GNSS integrity, hold the queue drain, stop the heartbeat, and push unknown-source samples. A power cycle clears latched faults. The chip runs time-scaled (100 µs per clock).
- Ground: USGS ground heights for a flying area, kept for use with no signal (ADR 0015).
- Mission: read-only example route.
- Recorder: recent events, deterministic frame replay and local JSON export.

## Recorder and replay

Every frame contains a logical timestamp, sensor queue/validity state, abstract governor outcome, scenario flags, synthetic display values and a stable SHA-256-derived fingerprint. Replay selects an existing immutable frame and does not re-run the simulator. Export writes the recorded frames to the app's private data directory.

## Explicit limitations

- This is not an embedded Python runtime; C# model parity still needs automated golden-vector tests.
- No aircraft dynamics, aerodynamic model, flight envelope, flight-control law, motor allocation, ESC protocol or actuator output is implemented.
- Synthetic values and software timing are not hardware timing or flight-safety evidence.
- The 3D view is a schematic wireframe, not a dimensionally accurate vehicle or physics model.
- The application has no hardware, radio or aircraft connection. Its only network use is the ground data download on the Ground tab.
