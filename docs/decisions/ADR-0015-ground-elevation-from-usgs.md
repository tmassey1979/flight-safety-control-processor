# ADR 0015: Ground elevation from USGS, downloaded before takeoff

**Status:** Accepted, 2026-12-22 (owner: elevation data, and a 30 m tree buffer)

## Context

The 400 ft limit in 14 CFR 107.51(b) is a height above the ground under the aircraft, but the controller measured height above the takeoff point. Over hills the two differ. The trip home also used a fixed 15 m above takeoff, which a hill can exceed.

## Decision

- Use the USGS 3D Elevation Program 1/3 arc-second map (about 10 m, public domain), downloaded for the flying area and kept on the device.
- Keep a 30 m clearance above the ground by default for missions, "fly here" and the trip home. It is a setting.
- Put download, storage and rules in `src/Fscp.Terrain`, with no screen code and no packages.
- Give the controller a small checked table of lowest and highest ground per cell. See [the design](../architecture/ground-elevation.md).

## Consequences

- The app needs internet permission on Android, used only for this download.
- Outside USGS coverage, heights are still measured from the takeoff point.
- The map has no trees or buildings. The clearance helps, but the obstacle sensors stay in charge.

## Alternatives considered

- USGS 1 m map: better detail, but it does not cover everywhere and is far larger. The controller table uses cells of 10 m or more.
- Asking a web service for each height: needs a signal in flight.
- One height per cell: smaller, but unsafe with bigger cells, because a peak or a dip inside a cell is lost.
