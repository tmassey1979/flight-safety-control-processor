# Ground elevation data

The app downloads bare-ground heights before takeoff, so the altitude limit, missions and the trip home can follow the ground with no signal. Decision: [ADR 0015](../decisions/ADR-0015-ground-elevation-from-usgs.md). Code: `src/Fscp.Terrain`, tests in `src/Fscp.Terrain.Tests`.

## Source

- US Geological Survey 3D Elevation Program, 1/3 arc-second seamless map: one height about every 10 m. Public domain, no account or key.
- Covers the lower 48 states, Hawaii, Puerto Rico, some territories and parts of Alaska.
- USGS reports a vertical error of about 0.82 m RMSE for the lower 48 states, and says it varies a lot with source data, slope and land cover.
- One-degree tiles of about 400 MB are read in parts from the public `prd-tnm` storage: the index, then only the blocks needed. A 3 km radius is about 2 MB on the device.
- No name, account or device details are sent. USGS can see the network address and which blocks were asked for.

**The map has no trees, buildings, towers or wires. It never replaces the obstacle sensors.**

## Height rules

All heights are above the takeoff point. They come from differences between two places on the map. GPS altitude is never compared with a map height, because the two use different zero levels.

| Rule | Value |
|---|---|
| Ceiling at a place | lowest ground nearby - takeoff ground + limit - 5 m margin |
| Lowest height for missions, "fly here" and the trip home | highest ground nearby - takeoff ground + clearance |
| Clearance | 30 m by default (owner, 2026-12-22), adjustable from 10 to 100 m. Some trees are taller than 30 m |
| "Nearby" for the ceiling | 50 m (10 s at 5 m/s), so a descent starts before the ground drops away |
| "Nearby" for the clearance | the cell and its neighbours |
| Takeoff ground | the cell's highest value for the ceiling and its lowest for the clearance, so both err on the safe side |

- The clearance does not raise the 400 ft limit, which is measured from bare ground.
- The clearance does not apply to takeoff, landing or flying by stick.
- Every leg of a route is checked along its whole length.
- Where the ground is too steep to meet both rules, a mission is refused. The trip home flies at the ceiling, and the obstacle sensors lead.

## Missing data and lost GPS

| Situation | Result |
|---|---|
| No table loaded | The limit is measured from the takeoff point, as before, and the status says so |
| Any cell of the table without data | The app does not make the table |
| Table damaged, or not covering the geofence plus 60 m (look-ahead and one cell) | The controller refuses the whole table |
| GPS lost | No map lookup. Hold altitude and level, then land on the range sensor |

## Table for the flight controller (FSTR version 1)

Up to 128 x 128 square cells, each with its lowest and highest ground. Bigger areas use bigger cells and stay safe because both values are kept. The largest table is 512 Kbit of cell data, which fits two UltraRAMs. It is loaded only while disarmed, before the waiver and the mission, and is locked at arming.

Little endian, 64-byte header:

| Byte | Type | Field |
|---|---|---|
| 0 | 4 bytes | `FSTR` |
| 4 | u16 | version, 1 |
| 6 | u16 | header bytes, 64 |
| 8, 10 | u16, u16 | rows, columns |
| 12 | u32 | cell size, cm |
| 16, 20 | i32, i32 | latitude and longitude of the south-west corner, 1e-7 degree |
| 24 | i32 | reference height, dm |
| 28, 32 | u32, u32 | mm per degree of latitude and of longitude |
| 36 | u16 | clearance, dm |
| 38 | u16 | ceiling margin, dm |
| 40, 44 | u32, u32 | map date and table date, Unix seconds |
| 48 | u32 | payload bytes |
| 52 | u32 | CRC-32 of the payload |
| 56 | u32 | 0 |
| 60 | u32 | CRC-32 of bytes 0 to 59 |

The payload runs from the south row to the north row, each from west to east. Each cell is an i16 lowest and an i16 highest, in dm above the reference, rounded down and up. The CRC-32 is the zlib one.

## Not done yet

- No link sends the table from the app to the controller.
- The app has no planned route, so the route check in `TerrainRules.CheckRoute` is not used by a screen yet.
