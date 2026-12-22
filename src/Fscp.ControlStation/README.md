# FSCP Control Station

.NET MAUI engineering workstation backed by a deterministic, local, non-actuating FSCP architecture simulator.

## Current capabilities

- One deterministic simulation clock drives all views.
- Sensor ingress model with per-source bounded queues, freshness checks, sequence tracking, queue high-watermarks and explicit overflow latching.
- Abstract fail-closed governor decision display: accept, reject or degraded response based on model health, deadlines and sensor-state validity.
- Deterministic fault injection for IMU, GNSS, range sensor, ingress drain/overflow, supervisor health and deadline misses.
- Recorded simulation frames with source and queue telemetry, scenario state and SHA-256-derived frame fingerprints.
- Frame-by-frame replay and local JSON session export.
- Projected wireframe 3D vehicle visualization driven by the same recorded attitude frame.
- CHIP tab: live cycle-accurate emulator of the FSCP FPGA fabric (`src/Fscp.ChipEmulator`, checked cycle for cycle against `hw/rtl/fscp_core.sv` by `hw/run_sims.sh`). It shows governor decisions and reasons, boundary records, per-source validity, supervisor latches and the AXI register map, with fault buttons and a chip power cycle. It runs time-scaled at 100 µs per clock.
- WAIVER tab: maximum altitude and FAA waiver (see below).
- Six original engineering views plus the 3D view, the CHIP tab and the WAIVER tab.
- Optional live phone sensor source (on by default, toggle on the Flight tab): roll, pitch and heading from the phone's orientation sensor, altitude and ground speed from GPS (barometric altitude as a fallback), and battery from the phone. IMU and GNSS ingress freshness follows real sample arrival. Range, propulsion and compute values stay synthetic. Location permission is requested on first launch.

## Maximum altitude and FAA waiver

The maximum altitude is 400 ft (121.92 m) above ground, the limit in 14 CFR 107.51(b). It can be set lower at any time. It can be set higher only while a complete waiver is saved and today is within its dates, and never above the waiver's own altitude. When the waiver expires, is removed or is replaced by one with another number, the limit returns to 400 ft. The rules are in `src/Fscp.FlightLimits` with tests in `src/Fscp.FlightLimits.Tests`.

SHOW WAIVER, on the Flight and Waiver tabs, opens a full-screen page to show anyone who asks: number, altitude, dates, holder, location, conditions, and the attached photo or PDF. It works offline. The page is marked EXPIRED or NOT VALID YET outside the dates.

- Details are typed in by the operator, stored in the app's private folder, and not checked with the FAA. Uninstalling the app deletes them.
- An altitude waiver does not replace FAA authorization for controlled airspace (14 CFR 107.41).
- The exception in 107.51(b) for flying near a structure is not modelled.
- The app has no aircraft connection, so today the limit is a setting and a check on the example mission. It does not stop an aircraft from climbing.

## Android launch fixes

The app needs an AppCompat theme (`Maui.MainTheme.NoActionBar` in `MainActivity`), and the CI debug APK must embed its assemblies (`-p:EmbedAssembliesIntoApk=true`). Without these it closes as soon as it opens. The app's target frameworks are narrowed in CI with `-p:FscpAppTargetFrameworks=...` so referenced libraries keep their own target.

## Model relationship

The C# simulator implements a cross-platform execution of the same documented architecture contracts exercised by the Python package: bounded per-source FIFO ingress, freshness/sequence validation, degraded-state propagation and fail-closed abstract governor decisions. It is not embedding or executing the Python interpreter in MAUI, and it does not implement aircraft dynamics, flight envelopes, flight-control laws, motor mixing or actuator output. The Python unit-test suite remains the reference verification suite for the Python model; parity tests between the C# and Python implementations are a next verification task.

## Safety boundary

This is offline architecture research software. No network, serial, GPIO, ESC, motor, actuator or aircraft connection exists. Attitude, altitude, speed and battery are synthetic model values unless the phone sensor source is enabled, in which case they are the host phone's own readings; propulsion feedback is always synthetic. The governor's "simulation_fixture_permitted" assessment is an injected test fixture, not a real vehicle safety determination. The 3D mesh is schematic and is not an aerodynamic, collision or structural model. Do not use this application to operate an aircraft or connect it to physical actuators.

## Build

Requires the .NET 10 SDK and .NET MAUI workload.

    dotnet workload install maui
    dotnet build src/Fscp.ControlStation/Fscp.ControlStation.csproj -f net10.0-android

For Windows:

    dotnet build src/Fscp.ControlStation/Fscp.ControlStation.csproj -f net10.0-windows10.0.19041.0
