# FSCP Control Station

Engineering workstation for Android, Windows, Linux and Raspberry Pi, backed by a deterministic, local, non-actuating FSCP architecture simulator.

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
- GROUND tab: downloads ground heights for a flying area, for use with no signal (see below).
- Six original engineering views plus the 3D view, the CHIP tab, the WAIVER tab and the GROUND tab.
- Optional live phone sensor source (on by default, toggle on the Flight tab): roll, pitch and heading from the phone's orientation sensor, altitude and ground speed from GPS (barometric altitude as a fallback), and battery from the phone. IMU and GNSS ingress freshness follows real sample arrival. Range, propulsion and compute values stay synthetic. Location permission is requested on first launch.

## Maximum altitude and FAA waiver

The maximum altitude is 400 ft (121.92 m) above ground, the limit in 14 CFR 107.51(b). It can be set lower at any time. It can be set higher only while a complete waiver is saved and today is within its dates, and never above the waiver's own altitude. When the waiver expires, is removed or is replaced by one with another number, the limit returns to 400 ft. The rules are in `src/Fscp.FlightLimits` with tests in `src/Fscp.FlightLimits.Tests`.

SHOW WAIVER, on the Flight and Waiver tabs, opens a full-screen page to show anyone who asks: number, altitude, dates, holder, location, conditions, and the attached photo or PDF. It works offline. The page is marked EXPIRED or NOT VALID YET outside the dates.

- Details are typed in by the operator, stored in the app's private folder, and not checked with the FAA. Uninstalling the app deletes them.
- An altitude waiver does not replace FAA authorization for controlled airspace (14 CFR 107.41).
- The exception in 107.51(b) for flying near a structure is not modelled.
- The app has no aircraft connection, so today the limit is a setting and a check on the example mission. It does not stop an aircraft from climbing.

## Ground data

The GROUND tab downloads bare-ground heights from the US Geological Survey for up to about 6 miles around a place, and keeps them on the device. CHECK shows the ground height there and the lowest and highest safe heights around it as a takeoff point. The clearance above the ground is 30 m unless changed. The map has no trees, buildings or wires. Rules, data source and limits are in `docs/architecture/ground-elevation.md`.

- The phone's location is used only to fill in the place. It is not recorded or exported.
- The download is the app's only network use.

## Projects

One set of screens (`Fscp.ControlStation.UI`) runs on every device. `Fscp.ControlStation.Core` holds the simulator, `Fscp.ControlStation.Android` the phone app and `Fscp.ControlStation.Desktop` the Windows, Linux and Raspberry Pi app. See ADR 0014. Only the phone offers phone sensors; other devices start on the simulator.

Two things close the Android app at launch if removed: the AppCompat theme (`FscpTheme`) and `EmbedAssembliesIntoApk` in the project file.

Pages are redrawn four times a second. `LivePage` holds a redraw while a finger is down, because replacing a button mid-tap loses the tap.

## Model relationship

The C# simulator implements a cross-platform execution of the same documented architecture contracts exercised by the Python package: bounded per-source FIFO ingress, freshness/sequence validation, degraded-state propagation and fail-closed abstract governor decisions. It is not embedding or executing the Python interpreter in the app, and it does not implement aircraft dynamics, flight envelopes, flight-control laws, motor mixing or actuator output. The Python unit-test suite remains the reference verification suite for the Python model; parity tests between the C# and Python implementations are a next verification task.

## Safety boundary

This is offline architecture research software. No serial, GPIO, ESC, motor, actuator or aircraft connection exists; the only network use is the ground data download. Attitude, altitude, speed and battery are synthetic model values unless the phone sensor source is enabled, in which case they are the host phone's own readings; propulsion feedback is always synthetic. The governor's "simulation_fixture_permitted" assessment is an injected test fixture, not a real vehicle safety determination. The 3D mesh is schematic and is not an aerodynamic, collision or structural model. Do not use this application to operate an aircraft or connect it to physical actuators.

## Build

Requires the .NET 10 SDK. The Android app also needs `dotnet workload install android` and the Android SDK.

    dotnet run --project src/Fscp.ControlStation.Desktop
    dotnet test src/Fscp.ControlStation.Tests
    dotnet publish src/Fscp.ControlStation.Android -c Debug

For a Raspberry Pi (64-bit), not yet tried on real hardware:

    dotnet publish src/Fscp.ControlStation.Desktop -c Release -r linux-arm64 --self-contained

Start it with `--drm` on a Pi that has no desktop. Set `FSCP_SCREENSHOTS` to a folder when running the tests to save a picture of every tab.
