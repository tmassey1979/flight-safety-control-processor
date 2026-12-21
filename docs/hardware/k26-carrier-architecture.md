# K26 custom carrier board: architecture draft (v0.1)

Status: draft v0.4 for Terry's review, 2026-12-21, updated for ADR-0007, ADR-0008 and FSCP-S-005/008/009/010, F-011, F-012. Nothing here is a schematic yet. Part numbers are candidates to check for stock and fit, not final picks. Numbers marked **TBD** are waiting on Terry.

Inputs: PR 8 pin plan (`docs/hardware/k26-custom-carrier-io-plan.md`, 54 PL pins on 3.3 V HD banks 43/44/45, channel A on bank 43, channel B on bank 44, shared/housekeeping on bank 45), AMD UG1091 (carrier card design), DS987 (K26 data sheet).

Terry's asks: ESCs on the board for up to 8 motors in various configurations (quad, hexa, octo, X8 coax), all IMUs and sensors on the board, power management on the board, Flux.ai if possible.

## 1. ESC drive: what the requirements now say

PR 8 (branch `feature/k26-custom-carrier-io-plan`) settles most of this. ADR-0007 and the revised requirements say:

- **FSCP-S-005 (revised)**: ESC outputs are driven only from the protected output-authority boundary in the K26 PL (governor ACCEPT/CONSTRAIN decisions). No operator, register or debug path reaches them.
- **FSCP-S-008**: motors-off safe state on reset, unconfigured FPGA, supervisor fault, stale authority, or loss of the boundary's refresh, enforced in hardware.
- **FSCP-S-009**: ESC power needs a hardware arming interlock and an emergency power cut that do not depend on the FPGA, processors or software.
- **FSCP-S-010**: bench tests with props off, current-limited supply, physical kill switch.
- **FSCP-F-011**: up to 8 motor outputs; motor count/layout (quad, hex, octo, X8 coax) is a validated configuration parameter; bad config = motors off.
- The FSCP still contains **no control laws or mixing**. The boundary gates an "independently specified command source that the governor has authorized".

- **ADR-0008 / FSCP-F-012 (Terry's choice)**: flight control comes from **ArduPilot running on the K26 A53 cores** (Linux, PREEMPT_RT). It writes per-motor setpoints to a PL register block; the boundary forwards them to the ESC encoders only while the governor decision is fresh ACCEPT/CONSTRAIN and the arming interlock is closed. Motor layout is set in ArduPilot's frame settings and mirrored in an FSCP layout register; a mismatch means motors off.

So the board needs **no separate flight MCU**. Terry confirmed (2026-12-21) the flight processor should run on the built-in ARM cores; ADR-0008 places ArduPilot on the A53s (the R5F has no ArduPilot port).

**Fallback: external ESP32-DevKit1.** The board gets an optional header (UART + SPI + 3.3 V + GND) so an ESP32 running ArduPilot can supply setpoints to the same PL setpoint block, behind the same governor, safe-state gate and arming loop. Note that ArduPilot's ESP32 port is marked experimental and targets the classic ESP32 only, so the A53 route is the primary.

Still open (from ADR-0008): does ArduPilot read the sensors directly (SPI/I2C/UART exposed to Linux) or read FSCP's validated snapshot? The board wiring is the same either way, since every sensor already lands on PL pins; it's an RTL/software choice.

## 2. Block diagram

```
 Battery (TBD S) --> input protection --> current/voltage sense --+--> ESC power bus (raw Vbat) --> 8x ESC --> motors
                                                                 |
                                                                 +--> 5V main buck --> K26 VCC_SOM
                                                                 |                 +-> 5V aux (GNSS, CAN, peripherals)
                                                                 Battery --> arming switch + precharge (hardware loop, S-009) --> ESC power bus
 5V main --> 3.3V buck --> VCCO HD banks 43/44/45 (after SOM power-good)
 5V main --> LDO 3.3V "A" --> IMU A, baro A, GNSS A
 5V main --> LDO 3.3V "B" --> IMU B, baro B, GNSS B
 Housekeeping: power monitors + rail sequencer on PS-side I2C (MIO), not on the PL safety pins
```

## 3. Power management

- **Input**: battery cell count and max current **TBD** (sets FET ratings, bulk caps, connector). Reverse-polarity protection (ideal diode controller), eFuse/hot-swap on the logic branch, TVS for regen spikes from ESCs.
- **Sensing**: high-side shunt on the ESC bus plus digital power monitors (INA-class) on each logic rail. The external BMS stays on the RS-485 link already in the pin plan (`bms_*`, bank 45).
- **Rails**:
  - 5 V main buck for K26 `VCC_SOM` and peripherals. Size from DS987 SOM max power plus margin (KV260/KR260 kits feed the SOM 5 V; confirm current from DS987).
  - 3.3 V buck for VCCO of HD banks 43/44/45 (UG1091: VCCO within +3%/-2% at the SOM connector). Enabled only after the SOM's power-good, per DS987 sequencing.
  - Two separate low-noise 3.3 V LDOs, one per redundant channel, so a fault on A's sensor rail can't take down B.
  - ESC MCU/gate-driver logic is powered from the ESC side (its own regulator off the switched ESC bus), so it is dead when ESC power is cut and motor-side faults stay away from the K26 rails.
- **ESC power switch**: see 5.2; separate from the logic rails.
- **Sequencing/supervision**: a small sequencer or the PS-side PMU handles enable order; an independent windowed watchdog (TPS3431-class) closes the `sup_heartbeat` / `ext_wdt_ok` loop already in the pin plan.

## 4. Sensors on board (maps to PR 8 pins)

| Function | Channel A | Channel B | Candidate parts | Notes |
|---|---|---|---|---|
| IMU (SPI) | `imu_a_*` bank 43 | `imu_b_*` bank 44 | Use two *different* vendors for dissimilar redundancy, e.g. TDK ICM-4xxxx + Bosch BMI088 | Soft-mount or isolate from board flex; place over solid ground, far from ESC FETs |
| Air data / baro (SPI) | `air_a_*` | `air_b_*` | Bosch BMP390, TE MS5611-class | Foam cover against prop wash and light |
| GNSS (UART + PPS) | `gnss_a_*` | `gnss_b_*` | u-blox M10/F9-class modules | Antennas on u.FL; modules onboard, antennas can't be |
| Magnetometer (I2C) | `mag_*` bank 45 | (single) | Bosch BMM350 / ST IIS2MDC-class | **Warning**: ESC currents on the same board will swamp an onboard mag. Plan a footprint for an off-board mag on a cable/mast as the fallback |
| CAN-FD | `can_a_*` | `can_b_*` | TCAN1042-class transceivers | Feedback bus; ESC telemetry could come in here |
| RS-485 (BMS) | `bms_*` | | THVD-class transceiver | |
| Time ref | `time_pps_in` | | | |
| Discretes | `disc_in[0:3]` | `disc_in[4:7]` | Protected inputs (series R + clamp) | |

Spare HD pins: 2 on bank 43, 2 on bank 44, 11 on bank 45 (see pin table). PS MIO handles UART console, I2C housekeeping, SD/eMMC, Ethernet if wanted.

## 5. ESC section

### 5.1 Signal path (meets S-005, S-008, F-011)

```
ArduPilot on A53 --(setpoint registers in PL)--> K26 governor --> output-authority boundary --> DShot encoder (PL)
   --> esc_cmd[0:7] (PL pins, new "output authority" group) --> safe-state gate buffer --> 8 ESC MCUs
```

- **esc_cmd[0:7]**: 8 PL outputs. Fits in bank 45's 11 spare HD pins (plus `esc_refresh` and `esc_oe_req`), or split 4/4 across A/B banks if channel independence is wanted. The pin generator only accepts these once this interface is reviewed (ADR-0007), as a separate group.
- **Safe-state gate (S-008), all hardware, no software in the loop**: an 8-bit buffer with output enable (74LVC541-class) between the PL pins and the ESCs, with pull-downs on the ESC side. Its OE is the AND of:
  1. FPGA configured (`DONE` from the SOM) and PS/PL out of reset,
  2. `sup_fault_n` high,
  3. `ext_wdt_ok` / a retriggerable refresh monitor fed by `esc_refresh`, which the boundary toggles only while authority is fresh (missed toggle = outputs off within a fixed time),
  4. the arming interlock from 5.2 in the "armed" state.
  Disabled buffer = lines held low = ESCs see no DShot frames = motors stay off.
- **Layout config (F-011)**: 8 numbered outputs with fixed silkscreen; motor count and geometry live in validated config, not hardware. Unpopulated channels are allowed.

### 5.2 Power path (meets S-009)

- ESC battery bus goes through a high-side MOSFET switch (back-to-back FETs with a smart high-side/eFuse driver) and a **precharge** resistor path for the ESC bulk caps.
- The switch enable is a hardwired series loop: remove-before-flight arming plug or key switch, **plus** an emergency-stop input (external kill switch / RC kill receiver output), **plus** a bench-mode current-limit jumper. No FPGA, MCU or software signal can close it; the K26 can only **read** arm and E-stop state on `disc_in` pins.
- The logic rails (K26, sensors) stay powered when ESC power is cut, so the FSCP keeps logging.

### 5.3 Motor power stages (onboard, heavy-duty MOSFETs)

Terry wants the board to drive the motors directly, so each of the 8 channels is a full 3-phase inverter on the carrier.

**Design point (assumed until Terry confirms):** up to 6S LiPo (25.2 V full), 40 A continuous / 60 A burst per motor.

| Item | Choice (candidate, check stock) | Why |
|---|---|---|
| MOSFETs | 60 V, <=2 mOhm, 5x6 mm PQFN class (e.g. TI CSD18540Q5B, Infineon OptiMOS 60 V) | 60 V gives margin over 6S plus regen spikes; also covers 8S if wanted later |
| Count | 2 in parallel per switch: 12 per motor, 96 total | keeps conduction loss per FET manageable at 40 A |
| Gate driver | 3-phase driver per motor with >=1 A gate drive, dead-time and OCP (TI DRV83xx class) | parallel FETs need strong gate drive |
| Per-motor controller | small ESC MCU (AT32F421 / STM32G0 class) running AM32 firmware, DShot input | proven open ESC firmware; telemetry back to K26 |
| Sensing | low-side shunt per motor + bus shunt, NTC per power stage | current limit, telemetry, thermal derate |
| Bulk caps | low-ESR electrolytics + ceramics at every bridge | ripple and regen |

**Board consequences**: 8 x 40 A = 320 A continuous total at full load. That needs busbars or 4 oz copper on the battery bus, more than one battery connector (e.g. 2 x AS150/XT90), and real airflow. This is the strongest reason to split into a logic board (SOM + sensors) stacked over a power board (8 inverters + arming switch).

### 5.4 Bench support (S-010)

- Bench-mode jumper that routes ESC power from a separate current-limited bench input instead of the battery.
- Kill-switch header in the E-stop loop, test points on every gate-buffer enable term, LEDs for armed / ESC power on / safe state.

## 6. Board-level

- K26 SOM is 77 x 60 mm on two SOM240 connectors. With 8 ESC power stages onboard the carrier will be large (roughly 130 x 130 mm or more) **TBD**. Alternative worth weighing: split into a logic board (SOM + sensors) stacked over an 8-ESC power board on a board-to-board connector, which also keeps motor noise away from the IMUs and mag.
- 8+ layer stack likely, for SOM240 fanout plus power planes.
- Thermal: K26 needs a heatsink or fan; ESC FETs need copper pour and airflow.

## 7. Questions for Terry

1. Confirm the power-stage design point: up to 6S, 40 A continuous / 60 A burst per motor (sets FETs, copper, connectors).
2. Board size and mounting pattern.
3. Keep the K26 heatsink/fan from the starter kits, or custom?
4. Add Flux MCP as a custom connector (`https://app.flux.ai/mcp`) so I can push blocks into a Flux project, or should I produce KiCad files in the repo instead?
