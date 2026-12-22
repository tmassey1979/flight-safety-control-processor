# FPGA Flight Control: Plan and Reference Model

**Status:** Plan plus a first reference model, 2026-12-21. Implements ADR 0010 (the FPGA flies the vehicle). Requirements: FSCP-F-011, F-012, F-013, F-014, S-003, S-008, S-011.

Simulation only so far. No gain, rate or limit in this document has been validated on an airframe. The example vehicle is illustrative.

## 1. Data flow in the PL

```
IMU_A/B/C SPI ─┐                                     operator / GCS / A53 mission
baro SPI ──────┤                                              │ setpoint requests
GNSS UART+PPS ─┼─> sensor front ends ─> validators ──> estimator ─┐   ▼
flow SPI ──────┤   (existing fscp      (existing      (attitude,  │  request governor
OBST-A/B CAN ──┘    ingress FIFOs)      fscp_sample_   altitude,  │  (accept/constrain/
                                        validator)     position,  │   reject, envelope)
                                                       obstacles) │       │
                                                                  ▼       ▼
                                   mode manager (per-fault-class response, F-013)
                                                                  │
                              position -> velocity -> obstacle limiter -> acceleration
                              -> attitude + collective -> rate -> torque -> mixer (<= 8 motors)
                                                                  │
                                     output-authority boundary (armed, layout valid, refresh)
                                                                  │
                                                     ESC protocol encoders -> ESCs
```

The A53/Linux side is non-critical. It runs the UI, telemetry, logging and mission planning, and it only sends requests. Losing it never removes stabilization (FSCP-F-007).

## 2. Blocks and planned loop rates

All rates are parameters. The values below are the planning baseline used by the reference model and should be confirmed by analysis.

| Block | Rate | Reference model | Notes for RTL |
|---|---|---|---|
| IMU front end + averaging of valid IMUs | 1 kHz or more (data-ready driven) | `estimator.py` | timestamp on GC pin capture |
| Attitude filter (quaternion, Mahony-style, gyro-bias integral, GNSS linear-acceleration compensation) | 1 kHz | `estimator.py` | Q2.30 quaternion, renormalize each step |
| Vertical filter (range > baro > GNSS height) | 1 kHz predict, per-sample correct | `estimator.py` | |
| Horizontal filter (GNSS 10 Hz) | 1 kHz predict | `estimator.py` | optical flow fusion: future |
| Obstacle picture (per-sector minimum range) | per pod frame (10 to 30 Hz) | `vehicle.py` radar model, `control.py` limiter | see section 4 |
| Rate loop (PI, inertia-scaled) | 1 kHz | `control.py` | |
| Attitude loop (quaternion error, P) | 1 kHz (could be 500 Hz) | `control.py` | |
| Velocity/altitude loops (PI) and position loop (P) | 1 kHz (could be 100 to 250 Hz) | `control.py` | |
| Mixer (pseudo-inverse, attitude-priority saturation) | 1 kHz | `mixer.py` | pseudo-inverse precomputed per layout; recompute on motor loss |
| Mode manager and request governor | 1 kHz | `manager.py` | |

## 3. Fault responses (FSCP-S-003, F-013)

| Condition | Response |
|---|---|
| Request malformed, stale or from the future | rejected; the active setpoint is kept |
| Request outside the envelope (geofence, ceiling, speed, climb) | constrained, with the reason recorded |
| Request stream stops | hold the current position |
| Obstacle picture invalid | keep flying, with horizontal speed capped |
| GNSS invalid | HOLD_LEVEL (hold altitude, level attitude); LAND if it lasts past the timeout |
| Range and baro invalid | LAND using GNSS height |
| All altitude sources invalid | LAND on the inertial estimate; disarm after the time to descend from the last known height |
| One IMU invalid | continue on the remaining IMUs |
| All IMUs invalid | **MOTORS_OFF: not recoverable** (S-011 limit) |
| Motor failure on hex, octo or X8 | reconfigure the mixer, then LAND |
| Motor failure on a quad | not recoverable in yaw; best effort, then LAND (S-011 limit) |
| Layout register invalid | cannot arm; outputs off (F-011, S-008) |

## 3a. Motor configurations and single-motor-failure tolerance (FSCP-F-011, S-011)

On 2026-12-22 the owner asked for 4, 6 or 8 motors, chosen by configuration. All three are in the mixer ROM (`gen_mixer_tables.py`), the fixed-point twin, the RTL golden vectors and the simulator. Each layout has a vehicle preset (`SUBSCALE_PRESETS` in `vehicle.py`), using the sizing thread's estimates: T-Motor MN5008 KV400 on 6S. The presets have **not been measured**.

| Layout | Props | Mass (est.) | Thrust limit per motor | Hover per motor | After losing one motor (simulated with the preset) |
|---|---|---|---|---|---|
| Quad X (4) | 17x5.8 | 5.5 kg | 29.9 N (throttle 76 %) | 13.5 N | **Not survivable.** The mixer cannot reconfigure, so the manager commands LAND on best-effort mixing, but the vehicle tumbles. This is a documented S-011 limit. Use a quad only where a crash is acceptable. |
| Hex X (6) | 17x5.8 | 6.25 kg | 29.9 N (throttle 76 %) | 10.2 N | Lands after any single loss, but yaw authority is marginal. Transient tilt reaches about 29 deg, drift up to about 16 m, touchdown up to about 2.3 m/s. |
| Octo X (8) | 15x5 | 8.65 kg | 25.9 N (throttle 87 %) | 10.6 N | Lands normally after any single loss: about 1 deg transient, 0.1 m drift, about 0.7 m/s touchdown. |
| Coaxial X8 (8) | | (octo preset used) | | | Lands normally after any single loss, the same as the octo. |

The throttle limit holds each motor inside the maker's best-efficiency rpm range: 6,000 rpm on 17-inch props and 7,000 rpm on 15-inch props. The thrust limit is the bench full-throttle thrust scaled by (rpm limit / full rpm)^2 (`SUBSCALE_THROTTLE_LIMIT`). Hover holds on all three presets across a motor time constant of 0.03 to 0.10 s. The **8-motor layout is recommended to build first**, because it is the only one that loses a motor without a hard transient.

### First build after the cost cuts (owner, 2026-12-22)

The first build uses Tarot 5008 340KV motors on 15x5.5 props, with about 2.2 kg of max thrust per motor. It weighs 8.5 kg, has thrust/weight about 2.1, and uses MicoAir 55A AM32 4-in-1 ESCs. These are the sizing thread's estimates, held in `FIRST_BUILD_8`. Simulated loss of any one motor: about 1 deg of transient tilt, 0.07 m of drift, and a normal landing at 0.7 m/s. After the loss, each remaining motor needs about 55 % of its thrust to hover. Hover holds across a motor time constant of 0.03 to 0.10 s.

**Current first build (owner, 2026-12-22, later): 6 motors on 6 arms (`HEX_X`).** This replaces the stacked 4-arm build described below. Motor order: M0 is at 30 deg right of the nose, then every 60 deg clockwise, with alternating spin (M0, M2, M4 one way; M1, M3, M5 the other). The preset `FIRST_BUILD_HEX` uses the sizing thread's working numbers: 8.2 kg, motors 0.50 m from the centre, 17x5.5 props, 3.0 kg per motor (assumed). Hover is at 46 % of full thrust. Simulated:

| Failure | Result |
|---|---|
| any one motor | lands, but hard: 23 to 53 deg of tilt, 9 to 16 m of drift, touchdown 1.3 to 4.1 m/s (worst: M1), heading held within 12 deg |
| one pack lost, packs joined on one bus (110 A cap = 81 % per motor) | lands normally, 1 deg, peak 46 A |
| one pack and one motor | same as one motor alone (peak 79 A, the cap does not bind) |
| two adjacent motors | falls (remaining motors saturate) |
| **three motors (one 4-in-1 controller)**, alternating or adjacent | **crash either way**. Alternating leaves three motors that all spin the same way, so there is no yaw control. Adjacent leaves the thrust centre off the CG. The mixer refuses both |

**Recommendation:** join the packs on one bus (as the sizing thread plans), and **drive the six motors from six single ESCs**, or from controllers carrying at most one motor each. Any split of three motors per controller turns one controller fault into a crash. A single ESC fault is then a one-motor loss, which lands but hard. Softening the hex motor-out transient is a control-tuning item (S-011 coverage).

**Frame update (owner, 2026-12-22): 8 motors stacked top and bottom on 4 arms.** The `COAX_X8` layout was already in the mixer, ROM tables and RTL vectors. Motor order: 0 to 3 are the top motors at 45, 135, 225 and 315 deg. 4 to 7 are the bottom motors under them, each spinning opposite to the motor above.

`FIRST_BUILD_COAX` uses the sizing thread's estimates: 8.4 kg, 17x5.5 props, motors 0.410 m from the centre (props 110 mm apart, 0.25 D), GNSS antennas 372 mm apart (heading baseline), magnetometer 226 mm behind centre, and 3.0 kg full thrust per isolated motor (untested). The lower rotors give 70 % of their commanded thrust in the upper wake (published coaxial tests; swept from 65 to 80 %).

**Finding: the mixer must know the lower-rotor ratio.** The mixer now takes a per-motor efficiency table (`eff`). It allocates real thrust and divides by the efficiency to get the command. If the controller is not told the ratio, a whole-arm loss flips the vehicle. With the ratio configured at 0.70, the simulated results are:

| Real lower-rotor ratio | Hover command | One motor lost (peak command on a remaining motor) | Whole arm lost |
|---|---|---|---|
| 0.65 | 53 % | lands, 1 deg, peak 81 % (top motor lost) | lands, 26 deg, 9 m drift, saturated |
| 0.70 | 51 % | lands, 1 deg, peak 76 % | lands, 29 deg, 12 to 13 m drift, saturated |
| 0.80 | 48 % | lands, 1 deg, peak 68 % | **flips** (lower rotors stronger than configured) |

Final sizing values (8.5 kg, 0.410 m) and a check of the proposed wiring: the top four motors go on one 4-in-1 ESC and battery side, the bottom four on the other.

| Failure | Result |
|---|---|
| any one motor | lands, about 2 deg, peak 77 % |
| all four top motors (one ESC or battery side) | lands, about 1 deg, peak 72 %. The lower rotors leave the wake when the top ones stop, and the mixer switches their efficiency back to 1.0 |
| all four bottom motors | lands, about 1 deg, peak 72 % |
| a whole arm (both motors) | **marginal**: does not flip, but about 50 deg of tilt and a 5.6 m/s touchdown. This is a hard landing, an S-011 coverage limit. It flips if the real lower rotors are stronger than configured |

The top/bottom wiring split is the right one: no single ESC or battery failure removes a whole arm. Surviving a whole-arm loss (a broken arm) is not claimed. The lower-rotor ratio must be measured on a thrust stand. The RTL mixer tables will fold `eff` in, and the efficiency switch on top-motor loss, when they are regenerated (not done yet).

**Separate battery packs (power board, 2026-12-22).** Pack 1 (INA228 at 0x40) feeds M0 to M3 (top). Pack 2 (0x44) feeds M4 to M7 (bottom). Each has its own 0.2 milliohm shunt, about 205 A full scale. When a pack's bus voltage drops out, `report_pack_lost(pack)` turns that pack's four motors off in the mixer and the vehicle lands. This is the same case as losing a top or bottom group: about 1 deg of tilt and a peak of 72 %. The remaining pack only ever feeds its own four motors (about 100 A at full throttle, under its 120 A rating), so no current cap is needed. Low-battery decisions use the lowest pack. Both monitors share `batt_alert_n`, so both are read to find which pack raised it.

**One battery pack lost on a shared bus** (applies only if the packs are paralleled, which was the earlier design). Each 10 Ah pack is rated for 120 A continuous, and full throttle on one pack could ask for about 200 A. When the INA228 monitors report a single pack, the PL:
- caps each motor's thrust so that every running motor at the cap draws `single_pack_current_a` (110 A). The current model is 25 A per motor at full thrust, scaling as (thrust fraction)^1.5, which gives a 67 % cap with 8 motors. The cap is recomputed after a motor loss.
- goes to LAND with reason `battery_pack_lost`.

Simulated: the vehicle lands at a peak of about 58 A and 1 deg of tilt. With one pack and one motor lost, it lands at a peak of about 60 A, touching down at about 1.9 m/s. The current figures are the sizing thread's estimates.

The flat 8-arm preset (`FIRST_BUILD_8`) was updated for the printed frame: 8.9 kg, 0.529 m, inertia estimated from the frame files. Losing any one motor gives about 1 deg of tilt.

**No radar pods on the first flights.** `obstacle_sensors_fitted = False` is a deliberate configuration. Arming logs "NO OBSTACLE SENSORS FITTED", and every status carries the flag, so the app can show it. The obstacle limiter is then off, with no 1 m/s blind cap. If the pods are fitted but go silent, that is still a fault: the 1 m/s cap applies. F-014 applies again once the pods are fitted. Motor speed may have to come back over bidirectional DShot on the `esc_cmd` wires, because the 4-in-1 boards list no telemetry pad. The carrier thread is handling the gate for that.

## 3b. When `esc_refresh` stops (output gate heartbeat, ADR 0007, ADR 0010)

The carrier's hardware gate blocks every motor if `esc_refresh` has no edge for 5 ms. The nominal rate is one edge per completed 1 kHz control cycle. The gate cannot tell flight from bench, and AM32 ESCs may need a zero-throttle re-arm after a cut. So in flight the refresh must stop **only when the PL can no longer produce valid motor commands**:

| Condition | `esc_refresh` |
|---|---|
| Single control-cycle overrun | Keeps toggling. The last valid command is held for that cycle. |
| Up to 2 consecutive overruns | Keeps toggling, last command held. |
| 3 consecutive overruns (no fresh command for 3 ms) | Stops. The gate cuts at 5 ms, so the commands really are stale. |
| Any latched fault with a flying response (HOLD_LEVEL, LAND, motor loss, sensor loss) | Keeps toggling. The fault is handled by the mode, not by the gate. |
| MOTORS_OFF mode (all IMUs lost; documented unrecoverable) | Stops. The manager already commands zero. |
| Disarmed, or any fault while disarmed or on the bench | Stops at once. |
| FPGA unconfigured, in reset, or the PL watchdog has tripped | Cannot toggle, so the gate blocks. |

The refresh generator is a separate small block that watches the mixer's command-valid strobe and the manager's mode register. It is never driven by Linux or the PS.

## 3c. Missions and RC link loss (FSCP-F-015, S-013; owner decision 2026-12-22)

**How the mission reaches the PL.** The ground station (the app) sends the mission to the A53. The A53 writes it, while disarmed, into a 64-entry waypoint table in PL BRAM over AXI4-Lite: position NED relative to home, yaw and hold time, plus a CRC. The PL validates the whole table against the envelope (geofence, ceiling, at least 1 m above ground, finite values). It accepts the table or rejects all of it, and reports the result in a status register. On arming, the table is write-locked. The PL never takes a mission from Linux while flying.

**Behaviour.**

| Situation | Response |
|---|---|
| No RC link before takeoff | Arming is refused. |
| Link lost during the mission | Keep flying the mission. Pilot requests are rejected until the link returns. |
| Link returns | The mission continues. Any pilot stick or setpoint request takes over (FLY). |
| Mission ends with the link up | Hold at the last waypoint for the pilot (battery rules still apply). |
| Mission ends with the link still lost | RETURN: climb to the return altitude (15 m), fly home, LAND. |
| Link lost in manual flight, no mission left | RETURN. |
| Battery below return cost + 20 % reserve | RETURN, link or not. The cost comes from the measured drain rate and the distance and height to home, with a 1.3x margin. |
| Battery below 10 % | LAND where it is. |
| More than 5 m outside the geofence | RETURN. |
| GNSS lost | HOLD_LEVEL, then LAND after the timeout. It cannot navigate home without position. |
| Obstacle in the path | The velocity limiter is always on, so the vehicle stops short. It does not route around (known limit, section 7). |
| RC kill received | The hardware kill stage cuts the motors, and the PL follows to MOTORS_OFF. Losing the kill receiver's signal cuts nothing. |

**Two pilot links (owner, 2026-12-22).** The primary link is `rc_rx` (2.4 GHz). The backup is `rc2_rx` (915 MHz). The primary has priority while it is healthy. The backup takes control when the primary is lost, or when the backup pilot sets the take-over switch on its own channel. Releasing the switch gives control back to a healthy primary. Either pilot's kill switch cuts the motors in hardware. The link-loss behaviour in the table above starts only when **both** links are lost. Each CRSF parser drops any frame that fails its CRC: the backup receiver prints boot text on the same line at power-up. Missing frames for `rc_timeout` (1 s) count as signal loss on that link.

**Ground station "fly here" (approved by the owner, 2026-12-22).** A `goto` request is checked by the governor like any setpoint: geofence, ceiling and staleness on arrival. Once accepted, the target is latched, so it needs no repeating. Any newer request replaces it, including stick movement. It is rejected while both links are lost. Its telemetry goes back on `rc_tx`: an obstacle summary (8 sectors plus up and down, about 16 B at 10 Hz) and a state frame (42 B at 5 Hz, section 3d). The transmitter reads only a status snapshot, so it cannot affect the control path, and stale sectors are sent as unknown.

**Lost-link time limit:** none (owner, 2026-12-22: "finish the mission").

**Maximum altitude (owner, 2026-12-22): 400 ft (121.92 m) above home, higher only with a waiver.** The app enters the FAA waiver, which the A53 passes to the PL while disarmed, before the mission. Waiver fields:

| Field | Type | Used by the PL |
|---|---|---|
| `number` | text (waiver or COA number) | must be non-empty; shown in the app |
| `max_altitude_m` | metres above home (app converts from whole feet) | the raised ceiling |
| `valid_from`, `valid_until` | UTC seconds (`valid_until` = end of the last valid day in the phone's local time) | the waiver applies only while GNSS UTC is inside this window |
| `holder`, `area` | text | not used for control; stored and shown in the app if anyone asks |

The PL refuses the waiver if it is malformed, outside its dates, or loaded without GNSS time. The ceiling is fixed at arming for the whole flight, and the waiver counts only if it stays valid for the maximum flight time (`max_flight_time`, 30 min) after arming. It never drops in flight. Arming is refused if any mission waypoint is above the active ceiling, for example when the waiver expired after the mission was loaded. Every mission waypoint and every request (including "fly here") is checked against the ceiling. Known limit: height is measured above the takeoff point, but the FAA limit is height above the ground under the aircraft. Over rising or falling terrain the two differ, so the operator must leave a margin (no terrain data yet). The waiver record travels under a CRC. The waiver's area restrictions are not checked by the PL; the geofence is the PL's area limit.

**Ground elevation (owner approved 2026-12-22; 30 m tree clearance by owner).** The app downloads USGS ground data before takeoff and builds an `FSTR` v1 table (layout in `src/fscp/flight/terrain.py`). The table holds up to 128 x 128 cells, each with the lowest and highest ground. It is CRC-32 checked and fits 2 UltraRAMs. The A53 loads it while disarmed, before the waiver and mission, and it is accepted or refused whole and locked at arming. The PL uses only ground differences from the home cell, never GNSS altitude against map height.

| Quantity | Rule |
|---|---|
| Ceiling at a position | legal ceiling (400 ft, or waiver) + lowest ground within max(1 cell, speed x 10 s) - home cell's **highest** ground - margin (5 m) |
| Floor (tree clearance) | highest ground within 1 cell - home cell's **lowest** ground + clearance (30 m, a setting) |
| Mission legs | every half cell along every leg, including the climb from home, must be between floor and ceiling; otherwise the whole mission is refused. Floor above ceiling also refuses it |
| Takeoff on a mission | climbs straight up to the floor before moving sideways |
| "Fly here" | target below the floor is raised to it; above the ceiling is lowered |
| Return home | height = highest floor along the line home, capped by the lowest ceiling on it; if the cap wins, it returns slowly (2 m/s) at the ceiling and logs it |
| No table | today's rule: height above takeoff, floor 0; status `absent` shown in the app |
| Table refused or not covering home and the geofence | `refused:<reason>`; the mission cannot use terrain |
| GNSS lost | no lookups; HOLD_LEVEL then LAND as before |

The floor applies to mission legs, "fly here" and the return, not to takeoff, landing or manual stick flight. The map is bare ground: trees taller than the clearance and buildings are only seen by the obstacle sensors, which still lead.

**Coverage limit.** While the link is down, these automatic limits are the only protection. The radio kill cannot be used, and the vehicle will not route around an obstacle. Mission parameters (geofence, return altitude, reserve) must be checked before every flight.

## 3d. State frame on `rc_tx`: battery and status telemetry (FSCP-F-015, S-013; owner, 2026-12-22)

The owner asked for battery levels on the ground. The state frame carries them, with position, mode and link state. It is a fixed 42-byte, little-endian payload sent at 5 Hz. The radio wraps it (a CRSF custom frame on the primary link). Bytes 0 to 39 are self-contained so that a satellite message can reuse them unchanged, with its signature in place of the CRC. The reference encoder and decoder are `src/fscp/flight/telemetry.py`.

| Offset | Size | Field |
|---|---|---|
| 0 | 1 | version (1) |
| 1 | 1 | mode: 0 disarmed, 1 fly, 2 hold level, 3 land, 4 motors off, 5 mission, 6 return |
| 2 | 1 | flags: b0 armed, b1 position valid, b2 altitude valid, b3 link 1 up, b4 link 2 up, b5 obstacle sensors fitted, b6 mixer saturated, b7 motor failed |
| 3 | 1 | battery state: 0 OK, 1 low (within 10 points of the return trigger), 2 returning on the reserve, 3 landing (below 10%), 4 pack lost. The worst state reached is held for the flight and resets at arming |
| 4 | 2 | u16 seconds since power-on |
| 6 | 8 | i32 north and i32 east of home [0.1 m] |
| 14 | 2 | i16 height above takeoff [0.1 m] |
| 16 | 6 | i16 velocity north, east, down [cm/s] |
| 22 | 2 | u16 heading [0.01 deg] |
| 24 | 2 | u8 current waypoint, u8 waypoints loaded |
| 26 | 1 | u8 charge used for decisions, the lowest pack [%] (255 unknown) |
| 27 | 1 | u8 packs OK |
| 28 | 5 | pack 1 (INA228 0x40): u16 voltage [10 mV], i16 current [0.1 A, + discharging], u8 charge [%] |
| 33 | 5 | pack 2 (INA228 0x44): same |
| 38 | 2 | u16 seconds until the battery return trigger at the present drain rate (0 reached, 0xFFFF unknown) |
| 40 | 2 | u16 CRC-16/CCITT-FALSE over bytes 0 to 39 |

A missing reading is sent as 0xFFFF (voltage), -32768 (current) or 255 (charge). The ground drops any frame with the wrong length, version or CRC. The transmitter reads only a status snapshot, so it cannot change flight state. The time-to-return uses the same 20-second drain rate as the return decision, so it is only as good as the charge estimate.

**Home frame (16 B).** Position in the state frame is relative to home, so a handheld that joins late or restarts also needs home. It is sent at arming and every 30 s: byte 0 is 0x81 (home frame, version 1); byte 1 is flags (b0 home set); then i32 latitude and i32 longitude in 1e-7 degrees, i32 altitude above mean sea level in cm, and a CRC-16 over bytes 0 to 13. Home is latched from the GNSS fix while disarmed and cannot move in flight.

**Rates.** Rates are settable. The long-range radio setting carries only about 50 to 115 bytes per second down (ExpressLRS telemetry bandwidth table), so the long-range preset sends the state frame at 1 Hz, the home frame every 30 s and no obstacle summary: about 43 bytes per second. The short-range preset is 5 Hz state and 10 Hz obstacle summary. Each frame is built when its slot comes up, so the newest data is always sent and nothing queues.

## 4. Obstacle frame format (OBST-A/B CAN-FD)

Proposed format, for agreement with the carrier thread. Each pod is a radar module with its own microcontroller that also reads the ToF sensor. It sends one obstacle frame per measurement cycle, split into 64-byte CAN-FD frames:

| CAN-FD frame | Content |
|---|---|
| ID `0x100 + pod` (pod 0 to 5) | header: version u8, pod u8, seq u16, timestamp u32 (FSCP time, µs), status u8 (radar ok, ToF ok, blocked, overtemp), n_detections u8, ToF grid present u8, CRC-32 of the whole frame |
| ID `0x110 + pod`, 2 frames | ToF 8x8 range grid, u16 mm per cell (0 = no return, 0xFFFF = invalid) |
| ID `0x120 + pod`, up to 4 frames | radar detections, up to 32 × 8 bytes: range u16 mm, azimuth i8 (0.5°), elevation i8 (0.5°), radial velocity i16 (cm/s), SNR u8, flags u8 |
| ID `0x0F0` (FSCP to pods) | time sync and TDM schedule: FSCP time u64, slot table (one slot per pod), so radars transmit in turn |

The PL checks seq, CRC, age and the status bits (FSCP-F-004). It then reduces every pod frame to a minimum range per horizontal sector plus up and down. The controller consumes that picture (`control.limit_velocity_for_obstacles`). A missing or stale pod marks its sectors invalid, and an invalid picture caps the horizontal speed.

## 5. Obstacle avoidance behaviour (FSCP-F-014)

For each sector with range `d`, the velocity toward it is limited to `sqrt(2 * a_brake * (d - d_min))`. Inside `d_min` the vehicle backs away at `push_gain * (d_min - d)`. In the reference simulation the vehicle flies at an obstacle at about 6 m/s and stops about 1.9 m from it with `d_min = 2 m`. It then **holds there. It does not route around the obstacle.** Path re-planning is future work and would come from the A53 as requests, still bounded by this limiter.

## 6. Verification plan

1. Python reference model plus vehicle simulator (`src/fscp/flight`, `tests/test_flight_control.py`). Done for the first version.
2. Fixed-point twin of the reference, with the word lengths chosen by error analysis against the float model.
3. Golden vectors from the fixed-point twin, and an RTL match per block (as was done for `fscp_core`).
4. SVA and SymbiYosys properties:
   - the mixer output stays within [0, t_max];
   - no output is produced unless armed with a valid layout;
   - mode transitions only go to defined states;
   - an invalid IMU leads to MOTORS_OFF.
5. Hardware-in-the-loop: RTL (Verilator) or the chip emulator driven by the vehicle simulator.
6. Staged hardware tests (S-010): bench with props off, then tethered, then free flight. Each stage needs hazard-analysis approval.

## 7. Known limits of the current reference model

- Yaw drifts slowly (about 0.03°/s in simulation) because no magnetometer is fused yet. The IIS2MDC/RM3100 is on the carrier; fusing it is next.
- The tilt command is limited to 30°. Attitude-loop overshoot reaches about 34° in aggressive moves.
- Optical flow is not fused yet.
- Motor failure is reported to the manager. Detecting it from ESC telemetry is future work.
- The vehicle model is a rigid body with first-order motors and linear drag. It has no blade flapping, ground effect or battery sag.
- "Always safe" is not achievable. The FPGA cannot recover from its own failure, power loss, loss of all IMUs, undetected obstacles, or structural or propulsion failure beyond what the layout tolerates (S-011).
