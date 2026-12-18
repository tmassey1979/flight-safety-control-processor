# FSCP Control Station — UI and simulator architecture

## Purpose

The MAUI application is a read-only engineering workstation for offline FSCP architecture research. It consumes immutable frames from a local deterministic C# simulator. It is not connected to a physical aircraft.

## Shared simulation clock

The simulator advances on a fixed 250 ms logical step. Each step generates deterministic synthetic source events, applies configured fault scenarios, enqueues accepted samples into bounded per-source queues, drains the queues, assembles a freshness snapshot, evaluates the abstract governor contract and records a frame. All views render the same frame sequence and deterministic fingerprint.

## Modeled pipeline

1. Deterministic source generation for IMU, GNSS and range channels.
2. Per-source bounded FIFO ingress with capacity, depth, high-watermark, accepted count and overflow count.
3. Freshness and missing-source classification.
4. Overall sensor-fabric validity.
5. Abstract object-separation fixture with clear, caution, hazard and unavailable labels.
6. Abstract fail-closed governor decision with supervisor and deadline checks.
7. Read-only immutable frame delivered to MAUI.
8. Bounded in-memory session recording, frame replay and local JSON export.

The C# implementation mirrors the documented Python architecture contracts for cross-platform MAUI execution. It does not embed the Python runtime. Cross-language golden-vector parity tests are a planned verification task.

## Fault injection

- IMU sample suppression.
- GNSS sample suppression.
- Range sample suppression.
- Ingress drain hold to force bounded queue overflow.
- Supervisor unhealthy.
- Deadline missed.
- Environmental observation feed unavailable.

Fault injection affects model inputs and abstract status only. It cannot change any physical output.

## Views

- Flight: attitude, navigation display, governor outcome and scenario controls.
- 3D view: schematic projected wireframe model driven by the same recorded attitude frame.
- Sensors: source validity, age, queue depth, capacity, high-watermark and overflow counters.
- Environment: synthetic object tracks, closest-approach labels, confidence and feed-fault injection.
- Propulsion: synthetic feedback-only values.
- Compute: illustrative, explicitly non-hardware utilization status.
- Mission: read-only example route.
- Recorder: recent events, deterministic frame replay and local JSON export.

## Recorder and replay

Every frame contains a logical timestamp, sensor queue/validity state, abstract governor outcome, scenario flags, synthetic display values and a stable SHA-256-derived fingerprint. Replay selects an existing immutable frame and does not re-run the simulator. Export writes the recorded frames to the app's private data directory.

## Explicit limitations

- This is not an embedded Python runtime; C# model parity still needs automated golden-vector tests.
- Environmental tracks are synthetic, two-dimensional fixtures. Closest-approach labels are not validated separation criteria.
- No aircraft dynamics, aerodynamic model, flight envelope, flight-control law, motor allocation, ESC protocol or actuator output is implemented.
- Synthetic values and software timing are not hardware timing or flight-safety evidence.
- The 3D view is a schematic wireframe, not a dimensionally accurate vehicle or physics model.
- The application has no hardware, network, radio or aircraft connection.

## Startup diagnostics

Startup now catches failures while resolving the application shell and constructing
individual tabs. A captured failure is displayed in an in-app diagnostic page with
a copy-to-clipboard action. Unhandled managed and Android exceptions are also
recorded to the app's private `last-crash.txt` file where the platform permits.
On Android 10 and newer, the native startup path also exports reports to the
public `Download/FSCP` folder, which can be opened with the phone's Files app.
A small startup marker is written before MAUI initialization; if the next launch
finds that marker, it exports a report that the previous startup did not complete.
The report includes device/OS details and the startup marker or exception text.
This is diagnostic instrumentation only; it does not imply the application has
been validated on a physical device.
