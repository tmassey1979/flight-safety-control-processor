# K26 lane board (crewed triple-lane architecture)

Status: proposal 2026-12-21; **small uncrewed build first, crewed later (Terry, 2026-12-22, see 1a)**. Originally following Terry's choice "Redesign for crewed now" (ADR-0012, FSCP-SYS-010 to SYS-013). FSCP-S-012 still applies: nothing built from this repository carries people until the lanes are built, the safety assessment is done and an airworthiness approval is granted. Sizing input (unreviewed): ~640 kg gross, 16 motors in 8 coaxial pairs, 28S (~108 V nominal, 117.6 V full), external ESCs with PWM and CAN, 4+ independent power buses, 440 lb limit for occupants and payload.

## 1. Two configurations from one design

The carrier splits into two stacked boards, which also settles the earlier "single vs stacked" question:

| Board | Subscale uncrewed vehicle (8 motors) | Crewed vehicle (16 motors) |
|---|---|---|
| **Lane board** (K26 SOM, sensors, logic power, links) | 1 board | **3 boards, one per lane (L1, L2, L3)** |
| **Subscale power board** (8 onboard 3-phase inverters, arming switch, ADR-0009) | 1 board, stacked under the lane board via a board-to-board connector | not fitted; B2B connector left empty |
| **Voter board** (one per ESC group) | not used | 4 boards, one per power bus / ESC group |

The lane board's board-to-board connector carries `esc_cmd[0:7]`, `esc_refresh` and the gate/arming signals to the subscale power board. In the crewed configuration those pins are unused and the voter links (section 4) carry the motor commands instead.

## 1a. Build now vs. room to grow (Terry, 2026-12-22)

Terry chose: **build the small uncrewed 8-motor vehicle now, keep the design able to grow to the crewed, higher-power vehicle later.** So the first boards are one lane board plus one subscale power board. Crewed-only circuits get footprints and pins now but are not populated (DNP), so growing later means populating parts and building more boards, not a redesign.

| Item | Small build now (populate) | Room to grow (footprint/pins, DNP now) |
|---|---|---|
| Lane board | 1 board, full sensor set | build 3 for crewed |
| Subscale power board (8 inverters, arming switch, safe-state gate) | yes, stacked via B2B connector | not used on crewed |
| Logic power input | from the 6S battery through the existing eFuse/5 V chain | isolated wide-input DC-DC (Traco TEP 75 half-brick family, input range picked when the pack voltage is fixed), fuse, surge clamp, 2S backup pack OR-ing |
| CCDL ports (bank 66) | DNP | ISO1452-class isolated transceivers + UCC12050 isolated supplies + locking connectors |
| Voter links (bank 66) | DNP | ISO1452 + UCC12050 + locking connectors |
| `lane_id[2:0]` straps | fitted as L1 (001) | set by harness on crewed |
| `can_a`, `can_b` | fitted; the single lane transmits (0-ohm TXD link fitted) | crewed: ISO1044 isolated transceivers; `can_b` and OBST buses listen-only (0-ohm removed) |
| OBST buses | lane may transmit and schedule pods (0-ohm fitted); pods built after the eval-board test | crewed: listen-only, pods free-run |
| Isolated-supply power budget | not needed | about +4 W per lane, so budget about 20 W per lane |

## 2. Sensors per lane

Each lane must fly alone (FSCP-SYS-010), so each lane keeps a full, self-checking sensor set. Every lane board carries the same parts. Part numbers follow the current stock-checked list in [k26-carrier-sensors.md](k26-carrier-sensors.md) and [k26-carrier-parts-status.md](k26-carrier-parts-status.md):

| Function | Per lane | Total (3 lanes) | Why per lane |
|---|---|---|---|
| IMU | ICM-45686 + BMI088 + ASM330LHHX | 9 | 2-of-3 voting inside the lane lets a lane flying alone still detect a bad IMU |
| Baro | BMP384 + MS5611 | 6 | in-lane comparison |
| GNSS | 2x ZED-F9P-04B, own antennas | 6 receivers, 6 antennas | GPS yaw needs two receivers; a lane flying alone must keep heading |
| Magnetometer | MMC5983MA onboard + RM3100 on the lane's own mast cable | 3 + 3 | heading backup when GNSS is lost |
| Optical flow | PMW3901 | optional on crewed | only useful within a few metres of the ground (landing); populate per test results |
| Lane power monitor | INA228 on the lane's own input | 3 | lane health |
| Obstacle pods | **shared**: 6 pods on the 2 OBST CAN-FD buses, every lane listens | 6 pods | see section 5 |
| Battery strings / power buses | **shared**: isolated CAN, every lane listens | | ADR-0012: every string monitored by all lanes |
| Pilot inceptors | **shared sensors, separate outputs**: each inceptor axis has triple sensors, one output per lane, on the lane's `can_a` | | ADR-0012 section 5 |
| Parachute status | discrete inputs (`disc_in`) per lane, status only | | deployment logic is independent of the lanes |

Dissimilarity (S-007): within a lane the IMUs and baros are already three or two different vendors. ADR-0012 also wants one dissimilar lane (other FPGA family or MCU). If the PSSA picks that, L3 becomes a different board design with the same connectors and sensor set.

## 3. Lane power, clock and reset

- **Input:** each lane is fed from a **different battery bus**. An isolated railway-class DC-DC (43 to 160 V input covers 28S from empty to full, about 50 W, TRACO TEP / RECOM RPA class; check stock) makes a 12 V lane rail, which feeds the existing logic power block (eFuse -> 5 V -> 3.3 V/1.8 V/LDOs).
- **Holdup:** a small 2S Li-ion backup pack per lane, ideal-diode ORed with the DC-DC output, so a bus dropout doesn't reset the lane. Budget about 15 W per lane (SOM + sensors) for at least 10 minutes. Pods are powered separately (section 5).
- **Clock and reset:** each lane has its own SOM clocks and its own reset supervisor and external watchdog (already in the pin plan as `sup_*`, `ext_wdt_ok`). Nothing is shared between lanes.
- **Lane ID:** `lane_id[2:0]` straps set by the lane's harness connector, so identical boards know whether they are L1, L2 or L3.

## 4. Links: CCDL between lanes and outputs to the voters

| Link | Count per lane | Physical layer | Notes |
|---|---|---|---|
| CCDL (cross-channel data link) | 2 (to each other lane), full duplex | isolated RS-485 (ISO1452 + UCC12050), single-ended LVCMOS18 pins on bank 66, 2 to 4 Mbit/s traffic at a 12.5 or 25 Mbit/s line rate (ADN4654 LVDS dropped: undefined output on an open input) | state/sensor exchange for consolidation; no lane needs another to fly |
| Voter command links | 4 (one to each ESC-group voter), TX | isolated RS-485 (ISO1452 + UCC12050 isolated supply), point-to-point | motor command stream with sequence number and CRC (ADR-0012) |
| Voter status links | 4, RX | isolated RS-485 | voted output and lane-voted-out status back to each lane |

Voter board (separate design, one per ESC group): small CPLD/FPGA doing mid-value select of the three lane streams, output to its 4 ESCs over CAN (Cyphal) and/or PWM, powered from its own bus, with the arming interlock and emergency cut (S-009) at its output. To be drawn after the lane board.

## 5. Shared obstacle pods with three listeners

- Pods free-run: one pod per bus is the time master and runs the radar TDM schedule, so no lane has to transmit on the OBST buses.
- **Lanes are listen-only in hardware**: each lane's OBST transceiver has TXD held recessive by default (jumper/0-ohm option to enable). A failed lane can't jam the obstacle buses. Pods acknowledge each other's frames.
- `obst_pod_en[0:5]` are not used on crewed lane boards. Pod power comes from a dedicated ORed feed from two battery buses, through per-pod load switches on the pods.

## 6. New and changed PL pins (for the FPGA thread)

New group on **HP bank 66 at 1.8 V** (bank 66 was reserved). It can share the 1V8_A regulator or get its own 1V8_C.

| Port | Dir | Standard | Count |
|---|---|---|---|
| `ccdl0_tx`, `ccdl0_rx` | out/in | LVCMOS18 to isolated RS-485 (ISO1452), 12.5 or 25 Mbit/s | 2 |
| `ccdl1_tx`, `ccdl1_rx` | out/in | LVCMOS18 to isolated RS-485 (ISO1452) | 2 |
| `vote_tx[0:3]` | out | LVCMOS18 to isolated RS-485 | 4 |
| `vote_rx[0:3]` | in | LVCMOS18 | 4 |
| `lane_id[2:0]` | in | LVCMOS18, one-hot strap (001, 010, 100 valid; anything else holds the lane out of the vote) | 3 |

Total 15 on bank 66 (PR 8, commit c88b760; former LVDS `_n` pins C4, D8, D5, C7 held as spares). Existing pins keep their roles, except: `obst_can_*_tx/stby` and `obst_pod_en[*]` unused on crewed builds; `can_a` = pilot inceptors and annunciator, `can_b` = battery-string / power-bus monitoring (both through isolated CAN transceivers); `esc_cmd[*]` and `esc_refresh` subscale only.

## 7. Open

- **Pack voltage and voter interface not fixed** (sizing thread, 2026-12-21): lead motor candidate changed to Geiger HPD20 + MC300 controllers (max 60 V, inputs RS-485/RS-232/analogue/digital, no CAN or PWM found), which would mean 14S buses (<= 60 V). Then the lane DC-DC needs an input range covering about 40 to 60 V (an 18-75 V or 14-160 V class module instead of 43-160 V), and the voter output to the controllers would be RS-485 rather than CAN/PWM. Waiting on Geiger's confirmation.

- Production-ready parts (Terry's ask): ICM-45686 and BMI088 have no authorized stock and PMW3901 is not a production part (see parts-status doc). For crewed lanes they need production-grade replacements with the same pins where possible (e.g. automotive/industrial IMUs such as ASM330LHHX, TDK IAM-20685 or Murata SCHA6xx class). Not swapped yet.
- INA228's 85 V limit is fine for the lane's own 12 V input but cannot sit directly on the 117.6 V pack; pack strings are monitored over `can_b` by their BMS.
- Dissimilar lane design (PSSA).
- Voter board design and its CPLD choice.
- Harness and connector standard for a crewed vehicle (locking, vibration-rated).
