# K26 custom carrier board: architecture draft (v0.1)

Status: draft v0.6 for Terry's review, 2026-12-21, updated for ADR-0007, ADR-0010 (supersedes ADR-0008) and FSCP-S-005/008/009/010, F-011, F-014; sensors and obstacle pods selected 2026-12-21. Nothing here is a schematic yet. Part numbers are candidates to check for stock and fit, not final picks. Numbers marked **TBD** are waiting on Terry.

Inputs: PR 8 pin plan (`docs/hardware/k26-custom-carrier-io-plan.md`, 54 PL pins on 3.3 V HD banks 43/44/45, channel A on bank 43, channel B on bank 44, shared/housekeeping on bank 45), AMD UG1091 (carrier card design), DS987 (K26 data sheet).

Terry's asks: ESCs on the board for up to 8 motors in various configurations (quad, hexa, octo, X8 coax), all IMUs and sensors on the board, power management on the board, Flux.ai if possible.


> **Crewed redesign (2026-12-21, ADR-0012):** this document describes the **single-lane subscale uncrewed vehicle** (8 motors, onboard drives). For the crewed vehicle the carrier becomes a **lane board** built three times, with external ESCs behind voters; see [k26-lane-board.md](k26-lane-board.md). The board is split into a lane board plus a stacked subscale power board, so both configurations share one lane board design.


> **Cost-down (Terry, 2026-12-22, "Do all three cuts"):** the first 8-motor vehicle uses **two ready-made MicoAir 55A 4-in-1 AM32 ESCs** (firmware AM32_F4A_4IN1_F421_2.17, DShot300/600, analog current output 12.75 mV/A), one per 4-motor block, instead of onboard inverters. The **radar pods and the handheld ground station come after the first flights**; the pod connectors stay on the board. The onboard-inverter design in 5.3 is kept as a documented future option, not built now. What changes:
> - The stacked board becomes a small **power distribution and arming board (PDB)**: 2x XT90-S in, a high-side MOSFET switch with precharge per block (S-009 arming plug, e-stop and radio-kill loop unchanged), bus current sense, and outputs to the two 4-in-1 ESCs.
> - The safe-state gate stays on the lane board and stays default-blocked, but uses an **OE-controlled bidirectional bus switch** (74CBTLV/SN74CBTLV3245 class) instead of a one-way buffer, so bidirectional DShot eRPM replies can reach the PL for the pre-arm check (neither shop page mentions a telemetry pad; `esc_telem` stays wired in case the real board has one).
> - Each ESC's analog current output goes to a small ADC on the PS housekeeping I2C (non-critical); total battery current stays on the INA228.
> - **As drawn by the schematic thread (2026-12-22, details in `k26-carrier-motor-power.md`):** gate switch SN74CB3Q3245PWR (the CBTLV part was out of stock); power board about 100 x 80 mm, 4 layers of 2 oz copper (the switch driver's 0.5 mm pitch rules out 4 oz); battery inputs are XT90-S pigtails on M5 pads (board-mount XT90 is rated only 45 A); bus shunt 0.1 milliohm; the radio kill **latches** until the arming plug or stop switch is cycled; arming plug and stop switch have two contacts each; **no bench-mode jumper** (a current-limited supply replaces the pack for bench tests, per S-010). Lane board estimate: 8 layers, about 130 x 115 mm with the crewed-only pads, about 100 x 90 mm without.

## 1. ESC drive: what the requirements now say

PR 8 (branch `feature/k26-custom-carrier-io-plan`) settles most of this. ADR-0007 and the revised requirements say:

- **FSCP-S-005 (revised)**: ESC outputs are driven only from the protected output-authority boundary in the K26 PL (governor ACCEPT/CONSTRAIN decisions). No operator, register or debug path reaches them.
- **FSCP-S-008**: motors-off safe state on reset, unconfigured FPGA, supervisor fault, stale authority, or loss of the boundary's refresh, enforced in hardware.
- **FSCP-S-009**: ESC power needs a hardware arming interlock and an emergency power cut that do not depend on the FPGA, processors or software.
- **FSCP-S-010**: bench tests with props off, current-limited supply, physical kill switch.
- **FSCP-F-011**: up to 8 motor outputs; motor count/layout (quad, hex, octo, X8 coax) is a validated configuration parameter; bad config = motors off.
- The FSCP still contains **no control laws or mixing**. The boundary gates an "independently specified command source that the governor has authorized".

- **ADR-0010 / FSCP-F-014 (Terry's choice, 2026-12-21, supersedes ADR-0008)**: **the FPGA flies everything.** State estimation, stabilization, the 8-motor mixer and obstacle avoidance all run in the PL with no Linux dependency. ArduPilot is dropped. The A53 is non-critical (UI, telemetry, mission planning).

So: no separate flight MCU, no ArduPilot, and every sensor used for flight is wired to PL pins (see section 4 and [k26-carrier-sensors.md](k26-carrier-sensors.md)). Radar and obstacle sensing: [k26-carrier-obstacle-sensing.md](k26-carrier-obstacle-sensing.md).

The earlier ESP32-DevKit1 ArduPilot fallback header is removed. If an ESP32 is ever added, it would only be a minimal backup for FPGA loss (a residual hazard under FSCP-S-011), and it would still go through the same arming and emergency-cut path.

## 2. Block diagram

```
 Battery (TBD S) --> input protection --> current/voltage sense --+--> ESC power bus (raw Vbat) --> 8x ESC --> motors
                                                                 |
                                                                 +--> 5V main buck --> K26 VCC_SOM
                                                                 |                 +-> 5V aux (GNSS, CAN, peripherals)
                                                                 Battery --> arming switch + precharge (hardware loop, S-009) --> ESC power bus
 5V main --> 3.3V buck --> VCCO HD banks 43/44/45 (after SOM power-good)
 5V main --> 1.8V buck --> VCCO HP banks 64/65 (obstacle pods, IMU C, flow, battery monitor)
 5V main --> 6 load switches --> obstacle pods (~12 W)
 5V main --> LDO 3.3V "A" --> IMU A, baro A, GNSS A
 5V main --> LDO 3.3V "B" --> IMU B, baro B, GNSS B
 Housekeeping: rail monitors + temperature on PS-side I2C (MIO); battery monitor on PL (flight-critical)
```

## 3. Power management

- **Input**: battery cell count and max current **TBD** (sets FET ratings, bulk caps, connector). Reverse-polarity protection and eFuse in one part on the logic branch (see `k26-carrier-power-block.md`), TVS for regen spikes from ESCs.
- **Sensing**: high-side shunt on the ESC bus plus digital power monitors (INA-class) on each logic rail. The external BMS stays on the RS-485 link already in the pin plan (`bms_*`, bank 45).
- **Rails**:
  - 5 V main buck for K26 `VCC_SOM` and peripherals. Size from DS987 SOM max power plus margin (KV260/KR260 kits feed the SOM 5 V; confirm current from DS987).
  - 3.3 V buck for VCCO of HD banks 43/44/45 (UG1091: VCCO within +3%/-2% at the SOM connector). Enabled only after the SOM's power-good, per DS987 sequencing.
  - Two separate low-noise 3.3 V LDOs, one per redundant channel, so a fault on A's sensor rail can't take down B.
  - ESC MCU/gate-driver logic is powered from the ESC side (its own regulator off the switched ESC bus), so it is dead when ESC power is cut and motor-side faults stay away from the K26 rails.
- **ESC power switch**: see 5.2; separate from the logic rails.
- **Sequencing/supervision**: a small sequencer or the PS-side PMU handles enable order; an independent windowed watchdog (TPS3431-class) closes the `sup_heartbeat` / `ext_wdt_ok` loop already in the pin plan.

## 4. Sensors on board

Full table, pins and rail budget: [k26-carrier-sensors.md](k26-carrier-sensors.md). Every flight sensor goes to PL pins. Summary:

| Function | Channel A | Channel B | Shared |
|---|---|---|---|
| IMU | TDK ICM-45686 (bank 43) | Bosch BMI088 (bank 44, +2 pins) | ST ASM330LHHX third vote (HP bank 65) |
| Baro | Bosch BMP390 (bank 43) | Infineon DPS310 (bank 44) | |
| GNSS | u-blox ZED-F9P-04B | u-blox ZED-F9P-04B (moving-baseline GPS yaw) | |
| Magnetometer | | | ST IIS2MDC onboard, PNI RM3100 off-board (bank 45) |
| Optical flow | PixArt PMW3901 (HP bank 64) | | |
| Radar + ToF pods | 3 pods on OBST-A CAN-FD (bank 64) | 3 pods on OBST-B CAN-FD (bank 65) | IWR6843AOP + VL53L8CX per pod |
| Battery monitor | | | TI INA228 (HP bank 65) |
| CAN-FD (ESC telemetry) | `can_a_*` | `can_b_*` | |
| RS-485 (BMS) | | | `bms_*` |
| Housekeeping (PS MIO) | | | 5x INA238, 2x TMP117 |

## 5. ESC section

### 5.1 Signal path (meets S-005, S-008, F-011)

```
PL flight controller (estimation, stabilization, mixer, avoidance; ADR-0010) --> governor --> output-authority boundary --> DShot encoder (PL)
   --> esc_cmd[0:7] (PL pins, new "output authority" group) --> safe-state gate buffer --> 8 ESC MCUs
```

- **esc_cmd[0:7]**: 8 PL outputs. Fits in bank 45's 11 spare HD pins (plus `esc_refresh` and `esc_oe_req`), or split 4/4 across A/B banks if channel independence is wanted. The pin generator only accepts these once this interface is reviewed (ADR-0007), as a separate group.
- **Safe-state gate (S-008), all hardware, no software in the loop**: an 8-bit buffer with output enable (74LVC541-class) between the PL pins and the ESCs, with pull-downs on the ESC side. Its OE is the AND of:
  1. `PWRGD_PL` from the SOM (FPGA `DONE` is not on the K26 connectors; configuration is proven by item 2, since only a configured FPGA can toggle `esc_refresh`),
  2. a retriggerable refresh monitor fed by `esc_refresh`, which the **PL flight controller itself** toggles every control cycle (no software, no A53 involvement),
  3. the arming loop from 5.2 in the "armed" state.
  Disabled buffer = lines held low = ESCs see no DShot frames = motors stay off.
- **Gate details (pins assigned in PR 8, bank 45, 3.3 V):** `esc_cmd[0..7]` on SOM240_1 C22, C23, C24, D17, C20, A15, D20, D21; `esc_refresh` on B21. The refresh monitor is an AC-coupled missing-pulse detector (charge pump or retriggerable monostable, 74LVC1G123-class), so a refresh line stuck high **or** low blocks the outputs. All nine gate inputs have pull-downs, and the gate defaults to blocked, because HD pins float during FPGA configuration. Arm and e-stop states are read back on `disc_in[0]` and `disc_in[1]`.
- **In flight, faults don't cut the motors** (ADR-0010): an A53/Linux crash, a stale command source or a latched FSCP fault are handled by the PL flight controller, which keeps flying. The gate only drops the outputs when the vehicle is disarmed, on the bench, or the FPGA itself is lost (not configured or stopped refreshing). `sup_fault_n` is therefore *not* an input to the gate; it stays a status line to the external supervisor.
- **Layout config (F-011)**: 8 numbered outputs with fixed silkscreen; motor count and geometry live in validated config, not hardware. Unpopulated channels are allowed.

### 5.2 Power path (meets S-009)

- ESC battery bus goes through a high-side MOSFET switch (back-to-back FETs with a smart high-side/eFuse driver) and a **precharge** resistor path for the ESC bulk caps.
- The switch enable is a hardwired series loop: remove-before-flight arming plug or key switch, **plus** an emergency-stop input (external kill switch / RC kill receiver output), (bench tests use a current-limited supply in place of the pack; no bench-mode jumper). No FPGA, MCU or software signal can close it; the K26 can only **read** arm and E-stop state on `disc_in` pins.
- The logic rails (K26, sensors) stay powered when ESC power is cut, so the FSCP keeps logging.

### 5.3 Motor power stages (onboard, heavy-duty MOSFETs)

Terry wants the board to drive the motors directly, so each of the 8 channels is a full 3-phase inverter on the carrier.

**Design point (confirmed by the sizing thread, 2026-12-22):** 6S LiPo (25.2 V full), 40 A continuous / 60 A burst per channel. Motor T-Motor MN5008 KV400 on all frames (Tarot X4/X6/X8): up to 33 A per motor at full throttle with 4 or 6 motors, 23 A with 8; hover 4 to 7 A. Totals at full throttle about 131 A (4), 197 A (6), 188 A (8). Packs: 6S 12 Ah (70 A continuous, 200 A burst), one pack for 4 or 6 motors, two for 8.

**Battery connectors (cost-down, 2026-12-22):** one **XT90-S** (anti-spark) connector per 4-channel block, matching the Turnigy 6S 10 Ah packs (XT90, 120 A continuous). Octo: one pack per block, about 70 A peak per block with Tarot 5008 340KV motors and 15x5.5 props (estimate ~17 A per motor). Quad/hex: one pack, up to ~25 A per motor. Octo: one pack per block. Quad: one pack on block A. Hex: one pack feeds both blocks through the harness (block B carries only channels 5-6).

| Item | Choice (candidate, check stock) | Why |
|---|---|---|
| MOSFETs | 60 V, <=2 mOhm, 5x6 mm PQFN class (e.g. TI CSD18540Q5B, Infineon OptiMOS 60 V) | 60 V gives margin over 6S plus regen spikes; also covers 8S if wanted later |
| Count | 2 in parallel per switch: 12 per motor, 96 total | keeps conduction loss per FET manageable at 40 A |
| Gate driver | 3-phase driver per motor with >=1 A gate drive, dead-time and OCP (TI DRV83xx class) | parallel FETs need strong gate drive |
| Per-motor controller | small ESC MCU (AT32F421 / STM32G0 class) running AM32 firmware, DShot input | proven open ESC firmware; telemetry back to K26 |
| Sensing | low-side shunt per motor + bus shunt, NTC per power stage | current limit, telemetry, thermal derate |
| Bulk caps | low-ESR electrolytics + ceramics at every bridge | ripple and regen |

**4, 6 or 8 motors from one board (Terry, 2026-12-22).** The subscale power board always has 8 channel footprints, laid out as two 4-channel blocks (block A = channels 1-4, block B = channels 5-8), each with its own battery feed, bulk capacitors and current shunt. A build populates only what its frame needs:

| Frame | Populated channels | Not populated |
|---|---|---|
| Quad (4) | block A: 1-4 | all of block B (FETs, drivers, ESC MCUs, caps, motor connectors) |
| Hex (6) | 1-4 and 5-6 | 7-8 |
| Octo / coaxial X8 (8) | 1-8 | none |

**First build: 8 motors** (Terry, 2026-12-22), changed the same day to **coaxial X8 (top and bottom motors on 4 arms)**. 4 and 6 stay supported. Estimated full throttle about 25 A per motor with 17 in props, so about **100 A per 4-motor controller and battery side**; the power board's switches, shunts, copper and trip setting must be checked at 100 A per side. Proposed split (pending FPGA-thread simulation, motor numbering on hold): 4 top motors on ESC A, 4 bottom motors on ESC B, so losing one ESC or pack leaves a motor on every arm.

- An unpopulated channel has no ESC MCU, so its gated DShot line goes nowhere and its pull-down keeps it low. Nothing else changes.
- The FPGA's validated layout register (FSCP-F-011) states motor count and geometry; the PL also checks, over one shared AM32 serial telemetry line (`esc_telem`, pin requested on bank 43; one-way gate buffers block bidirectional DShot replies), that ESC telemetry arrives from exactly those channels, and refuses to arm if a configured channel is silent or an unconfigured one answers.
- Unpopulated block B means the quad build also leaves out block B's battery connector and copper load, so it can use a lighter pack and harness.

**Board consequences**: 8 x 40 A = 320 A continuous total at full load. That needs busbars or 4 oz copper on the battery bus, more than one battery connector (e.g. 2 x AS150/XT90), and real airflow. This is the strongest reason to split into a logic board (SOM + sensors) stacked over a power board (8 inverters + arming switch).

### 5.4 Bench support (S-010)

- Bench-mode jumper that routes ESC power from a separate current-limited bench input instead of the battery.
- Kill-switch header in the E-stop loop, test points on every gate-buffer enable term, LEDs for armed / ESC power on / safe state.

### 5.5 Safety-pilot radio receiver

A safety pilot needs a radio link (sizing thread finding). Two parts:
- **RC input to the PL**: CRSF/ExpressLRS receiver on a UART (`rc_rx`, plus optional `rc_tx` for telemetry), read by the PL flight controller as pilot requests through the governor (FSCP-SYS-009, F-013). Pins requested from the FPGA thread (bank 45's last free pin and a bank 43 spare).
- **Hardware RC kill**: a second, independent receiver channel drives a PWM-to-switch stage in the emergency-cut loop (5.2), so the safety pilot can cut motor power with no FPGA or software involved (FSCP-S-009). **Decided (Terry, 2026-12-22):** only an actively received kill command opens the loop in flight; losing the kill receiver's signal does **not** cut the motors. Arming requires a healthy receiver. The ER4's failsafe must be set so its kill channel holds the not-killed value (or stops pulsing, which the stage treats as not-killed in flight) on signal loss; bench-test this.
- **Backup flight control over 900 MHz:** the same 915 MHz receiver feeds the PL with CRSF on `rc2_rx` (SOM240_2_C46, AH12, bank 43) and, on a separate output, drives the hardware kill stage. The kill path stays independent of the FPGA. Receiver setup (from ExpressLRS source, not bench-tested): output 13 = Serial RX, output 14 = Serial TX (CRSF); kill on output 5 or 9; avoid outputs 2, 3, 4 and 8 (ESP32 boot pins, may pulse at power-up). Output 14 is the ESP32 console and prints boot text, so the PL's CRSF parser must drop frames that fail CRC and treat missing frames as signal loss. Use different binding phrases for the Boxer and Pocket sets. US stock of the 915 MHz SuperP is unconfirmed, so its connector is not frozen until one is ordered. Trade-off: one 915 MHz receiver failure loses both backup control and backup kill, but the ER4 still covers the kill and the primary set still flies. Switchover rule (PL logic, FPGA thread): the primary link has priority while healthy; the backup link takes control when the primary is lost, or when the backup pilot flips a take-over switch. "Link lost" for the lost-link behaviour means **both** links lost.
- **Two independent kill paths:** the kill stage takes two PWM inputs (kill receiver 1 and the backup kill receiver) and opens the emergency-cut loop if **either** sends an active kill. Neither cuts power on its own signal loss. Because the backup is on another band with its own transmitter, a 2.4 GHz outage or a dead pilot transmitter still leaves a working kill.
- **Kill-stage decoding rules (pure hardware, per input; from the ExpressLRS failsafe behaviour):**
  - Each receiver's kill output is configured to **No Pulses** on signal loss (ExpressLRS factory default is Set Position at 1500 us, which must not be used), and output 3 is not used (it defaults to its lowest position).
  - **Kill** only on a valid pulse well above centre, about **> 1700 us for several consecutive frames**. No pulses, a 1500 us pulse, or a line stuck high or low never kills in flight.
  - **Arming** requires valid pulses in the not-kill range (about **< 1300 us**) from **both** receivers, which also catches a missing or factory-configured receiver.
  - Suggested circuit: per input, a retriggerable one-shot (74LVC1G123-class) timed at the threshold plus a flip-flop that samples the input at the one-shot's end (pulse longer than threshold = kill vote), followed by an RC/counter filter over several frames. No MCU or software.
  - Separate supplies or fuses for the two kill receivers.
- **Pre-flight checks (add to the S-010 procedure):** confirm both kill receivers are set to No Pulses on failsafe; confirm telemetry is off on the ER4 (it shares the pilot transmitter with the RP3); with props off, switch off each transmitter in turn and confirm the motors keep running (no kill) and that arming is refused while a receiver is silent; then confirm each kill switch cuts motor power.
- **Radio link loss (Terry, 2026-12-22):** the vehicle keeps flying its planned mission and waits for the link to return. If the link never returns, it finishes the mission and then returns home. Terry confirmed on 2026-12-22 that there is **no time limit**: with both links lost it finishes the mission. Noted risk: with no link the radio kills can't reach it, and 14 CFR 107.19(e) expects the remote pilot to be able to direct the aircraft, so missions should stay short and within visual line of sight. This is PL flight-controller behaviour (FPGA thread), not board hardware.
- Pins: `rc_rx` SOM240_1_B22 (D11, bank 45), `rc_tx` SOM240_2_B49 (AB11, bank 43).

### 5.6 Pilot radio and video link (Terry, 2026-12-22)

Ground station: Terry's dedicated handheld (Raspberry Pi, touch screen, joysticks, kill button; ground-station thread) drives the 2.4 GHz link through a RadioMaster Ranger Micro module and its kill button reaches the ER4 kill path. The 915 MHz Pocket stays a separate backup handheld. Missions load over the carrier's Ethernet before arming. No carrier change needed, for the first version (radar summary over ExpressLRS telemetry, see below).


| Function | Pick (stock and power to confirm by the sizing/pricing thread) | Board interface |
|---|---|---|
| Pilot radio | ExpressLRS 2.4 GHz: RadioMaster Boxer transmitter, RadioMaster RP3 V2 receiver (CRSF) | `rc_rx`/`rc_tx` to the PL (5.5), 5 V |
| Hardware kill receiver 1 | RadioMaster ER4 (ExpressLRS 2.4 GHz, PWM out, 4.5 to 8.4 V), bound to the pilot's transmitter; signal-loss output behaviour to bench-test |
| **Backup kill radio** (Terry, 2026-12-22) | separate transmitter and receiver on **ExpressLRS 915 MHz**: RadioMaster Pocket M2 (built-in 2.4 GHz off) + Bandit Nano 915 MHz module; receiver BETAFPV SuperP 14CH 915 MHz (3.5 to 8.4 V; stock not confirmed). **Also carries backup flight control** (Terry, 2026-12-22): one output pair configured as CRSF serial to the PL (`rc2_rx`), one PWM output to the kill stage | second kill-receiver connector; either kill input cuts motor power | PWM into the kill stage (5.5); own receiver, shared transmitter |
| Video | **Walksnail Ascent Lite kit** (cost-down 2026-12-22; input 3 to 12.6 V) + ground receiver with HDMI out; check the FCC label before buying | switched, filtered supply + one OSD serial line |

- **Video is self-contained and non-critical.** It is not brought into the K26 video path, so flight never depends on it. A camera into the K26 (MIPI on bank 66/GTH and the K26 EV video codec) stays a later option for recording or vision.
- **Flight-data overlay from the A53, not the PL:** the A53 (non-critical, already holds telemetry) drives the air unit's MSP DisplayPort OSD over a PS MIO UART (MIO 38-43 are free). No PL pins used.
- **Power:** a dedicated, LC-filtered **9 V buck** from the battery (the Ascent Lite's limit is 12.6 V, so never feed it from the pack, and 12 V leaves too little margin), load-switched with the enable on an A53 GPIO, fused at about 1.5 A, on a locking connector. Budget about 10 W. The unit runs very hot (40 C ambient limit), so mount it in moving air.
- **OSD serial logic level:** not stated by the maker. PS MIO is 1.8 V, so fit a level translator (and confirm the unit's UART level on the bench before connecting).
- **RF separation:** 5.8 GHz video, 2.4 GHz control, GNSS at 1.2/1.5 GHz, radar at 60 GHz. Mount the video antenna low or at the rear, at least 20 cm from the GNSS antennas (which go on top), and keep the video unit's cable away from the GNSS front ends.
- **Ground-station downlink (first version):** no data radio. A radar summary (nearest range in 8 sectors plus up/down, about 16 bytes at 10 Hz) and flight state go out over ExpressLRS telemetry on `rc_tx` through the RP3, about 320 B/s (unverified: CRSF-mode rate and custom-frame pass-through). Fallback if the bench test fails or a full radar picture is wanted: a non-critical radio on the A53 via the existing Ethernet port, needing only a power feed.
- Regulatory: FCC added new foreign-made drone parts, including data/communication links, to its Covered List in Dec 2025. Models authorized before then can still be sold, so buy current, already-authorized models.

## 6. Board-level

- K26 SOM is 77 x 60 mm on two SOM240 connectors. With 8 ESC power stages onboard the carrier will be large (roughly 130 x 130 mm or more) **TBD**. Alternative worth weighing: split into a logic board (SOM + sensors) stacked over an 8-ESC power board on a board-to-board connector, which also keeps motor noise away from the IMUs and mag.
- 8+ layer stack likely, for SOM240 fanout plus power planes.
- Thermal: K26 needs a heatsink or fan; ESC FETs need copper pour and airflow.

## 7. Questions for Terry

2. Board size and mounting pattern: must fit the Tarot X4/X6/X8 centre plates (328 to 338 mm), electronics and wiring budget 1.65 kg.
3. Keep the K26 heatsink/fan from the starter kits, or custom?
4. Add Flux MCP as a custom connector (`https://app.flux.ai/mcp`) so I can push blocks into a Flux project, or should I produce KiCad files in the repo instead?
