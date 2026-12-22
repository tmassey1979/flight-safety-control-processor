# ADR 0014: One control station app, on Avalonia

**Status:** Accepted, 2026-12-21 (owner)

## Context

The owner wants the phone app and the planned handheld ground station (Raspberry Pi 5 with a 7-inch touch screen) to be the same software, which knows which device it is on. The app used .NET MAUI, which Microsoft does not offer for Linux.

## Decision

Move the screens to Avalonia, which supports Android, Windows, Linux and Raspberry Pi OS. Keep one set of screens and small per-device projects:

| Project | Holds |
|---|---|
| `Fscp.ControlStation.Core` | Simulator, telemetry, crash reports. No screen code |
| `Fscp.ControlStation.UI` | Every screen, and `IDevice`, what a screen may ask of its device |
| `Fscp.ControlStation.Android` | Phone sensors, GPS and battery (through MAUI Essentials, without MAUI screens) |
| `Fscp.ControlStation.Desktop` | Windows and Linux; `--drm` draws directly to a Pi's screen |

## Consequences

- The MAUI project is removed. Its history is in git.
- The app still has no aircraft connection. Handheld screens, the radio link and live video are later work.
- The handheld will be recognised by an answer from its joystick controller (a Pico), not by screen size or operating system. It must never switch to simulated data by itself.

## Alternatives considered

- Keep MAUI with Avalonia's Linux backend: still in development when this was decided.
- Android on the Pi 5: unofficial builds with known camera-connector problems, where the video input would connect.
