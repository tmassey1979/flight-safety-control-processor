# FSCP Control Station

.NET MAUI visualization shell for the FSCP offline architecture simulator.

## Current scope

- Avionics-inspired dark control-station shell with six navigation views.
- Flight deck with synthetic attitude, heading, altitude and speed.
- Sensor freshness and injected IMU/GNSS fault indicators.
- Feedback-only synthetic propulsion RPM display.
- Illustrative compute utilization and architecture partition status.
- Read-only mission preview.
- In-memory event recorder.
- Simulation pause/resume and synthetic sensor-fault toggles.

## Safety boundary

This is a visualization prototype. It generates local synthetic telemetry and has no network, serial, GPIO, ESC, motor, actuator or aircraft connection. It does not implement flight-control laws, motor allocation, mission dispatch, sensor drivers, hardware telemetry, or flight-ready behavior. Propulsion is feedback-only, and utilization values are placeholders rather than K26 measurements. Do not use this application to operate an aircraft or connect it to physical actuators.

## Build

Requires the .NET 10 SDK and .NET MAUI workload.

    dotnet workload install maui
    dotnet build src/Fscp.ControlStation/Fscp.ControlStation.csproj -f net10.0-android

For Windows:

    dotnet build src/Fscp.ControlStation/Fscp.ControlStation.csproj -f net10.0-windows10.0.19041.0

The UI is isolated from the Python architecture model for now. A later adapter can consume versioned, read-only simulation telemetry contracts without giving the UI authority over critical processing.
