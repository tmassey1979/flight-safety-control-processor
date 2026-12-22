# K26 carrier: sensor selection

Status: selected 2026-12-21 at Terry's request ("pick out all of those sensors now"), revised the same day when Terry chose **"FPGA flies everything"** (ArduPilot dropped; the FPGA does state estimation, stabilization, mixing and obstacle avoidance). Every part is subject to a stock and price check before layout.

Principles:
- **Every sensor used for flight is wired to PL pins** so the FPGA reads it directly, with no Linux in the path. Only housekeeping (rail monitors, board temperature) stays on PS MIO.
- Redundant channels use **different vendors** (dissimilar redundancy).
- Channel A on PL bank 43 (3.3 V) and HP bank 64 (1.8 V); channel B on bank 44 (3.3 V) and HP bank 65 (1.8 V); shared on bank 45.
- Prefer SPI/UART/CAN-FD over I2C, since they are simpler and more deterministic to implement in RTL.
- ArduPilot driver support no longer decides parts; the FPGA thread writes the interface RTL.

## Selected parts

| # | Function | Part | Bus / pins | Why this part |
|---|---|---|---|---|
| 1 | IMU A | TDK **ICM-45686** | SPI, `imu_a_*` (bank 43) | Low noise, current TDK flagship |
| 2 | IMU B | Bosch **BMI088** | SPI, `imu_b_*` (bank 44) + `imu_b_cs2_n`, `imu_b_drdy2` | Different vendor, vibration robust; separate accel and gyro dies need 2 CS and 2 interrupts |
| 3 | IMU C (third vote) | ST **ASM330LHHX** | SPI, `imu_c_*` (HP bank 65, 1.8 V) | Third vendor, automotive grade; 2-of-3 voting in the FPGA |
| 4 | Baro A | Bosch **BMP384** | SPI, `air_a_*` (bank 43) | Low noise |
| 5 | Baro B | TE **MS5611-01BA03** | SPI, `air_b_*` (bank 44) | Different vendor |
| 6 | GNSS A | u-blox **ZED-F9P-04B** | UART + PPS, `gnss_a_*` | Dual-band (L1/L2), RTK; the ZED (not NEO) firmware can act as a moving base, which GPS heading needs (schematic thread finding) |
| 7 | GNSS B | u-blox **ZED-F9P-04B** | UART + PPS, `gnss_b_*` | With A gives moving-baseline **GPS yaw** (UBX RELPOSNED), so heading doesn't depend on a magnetometer next to 8 motor drives. Needs two L1/L2 antennas >= 30 cm apart; UART2 cross-linked between the receivers for RTCM |
| 8 | Magnetometer (onboard) | MEMSIC **MMC5983MA** | I2C, `mag_*` (bank 45) | I2C 0x30. Range is only +/-8 G, so keep it well away from motor currents; expected to be noisy near the power stage |
| 9 | Magnetometer (off-board) | PNI **RM3100** on a cable/mast | same `mag_*` bus through a TCA9617A I2C buffer | Best-in-class, away from motor currents |
| 10 | Optical flow | PixArt **PMW3901** with lens, facing down | SPI, `flow_*` (HP bank 64, 1.8 V) | GPS-denied position hold with the down radar/ToF pod |
| 11 | Radar + near-field ToF | 6 obstacle pods (TI **IWR6843AOP** + ST **VL53L8CX** each) | 2 CAN-FD buses, `obst_*` (HP banks 64/65) | See [k26-carrier-obstacle-sensing.md](k26-carrier-obstacle-sensing.md). The down pod also replaces the earlier VL53L1X rangefinder |
| 12 | Battery voltage/current | TI **INA228** + bus shunt | I2C, `batt_*` (HP bank 65, 1.8 V) | 85 V common mode, 20-bit; the FPGA needs it for low-battery and failsafe decisions |
| 13 | Motor telemetry | per-ESC MCU (AM32) current, temperature, RPM | bidirectional DShot on `esc_cmd[*]` and/or CAN-FD | Comes with the motor drives |
| 14 | Rail monitors (5 V, 3.3 V, 1V8_A, 1V8_B, 3V3_A, 3V3_B) | TI **INA226** x6 | I2C on PS MIO | Housekeeping only |
| 15 | Board temperature | TI **TMP117** x2 (near IMUs, near power stage) | I2C on PS MIO | Housekeeping; IMU temperature compensation can use each IMU's own sensor |

Removed in this revision: VL53L1X (covered by the down pod), the ESP32 ArduPilot fallback header, the ArduPilot driver column.

Not included: airspeed (no use on a multirotor), humidity, heated IMU enclosure (revisit after vibration tests).

## New PL pins (for the FPGA thread's pin plan)

Banks 43 and 44 are full (bank 44 used its 2 spares for the BMI088). Bank 45's spares go to the ESC outputs. So new flight sensors go on **HP banks 64 and 65 at VCCO = 1.8 V**; every part listed runs its I/O at 1.8 V (IWR6843AOP, ASM330LHHX, PMW3901 VDDIO, INA228 I2C, TCAN1044AV VIO). Confirm each in its data sheet.

| Port | Dir | Bank | Channel |
|---|---|---|---|
| `imu_b_cs2_n` | out | 44 (AB14) | B |
| `imu_b_drdy2` | in | 44 (AB15, HDGC, clock-capable) | B |
| `flow_sclk`, `flow_mosi`, `flow_cs_n` | out | 64 | A |
| `flow_miso`, `flow_motion` | in | 64 | A |
| `flow_rst_n` | out | 64 | A |
| `obst_can_a_tx`, `obst_can_a_stby` / `obst_can_a_rx` | out / in | 64 | A |
| `obst_a_pwr_en`, `obst_a_chain_en` | out | 64 | A |
| `imu_c_sclk`, `imu_c_mosi`, `imu_c_cs_n` | out | 65 | B |
| `imu_c_miso`, `imu_c_drdy` | in | 65 | B |
| `obst_can_b_tx`, `obst_can_b_stby` / `obst_can_b_rx` | out / in | 65 | B |
| `obst_b_pwr_en`, `obst_b_chain_en` | out | 65 | B |
| `batt_scl`, `batt_sda` | inout | 65 | shared |
| `batt_alert_n` | in | 65 | shared |

Freed pins (nothing to drive, now spare): `imu_a_rst_n` (bank 43, SOM240_2 C46), `imu_b_rst_n` (bank 44, C54), `air_b_drdy` (bank 44, A56). With them, bank 43 has 3 spares and bank 44 has 2. They are kept as spares rather than used for the new sensors, because those need 24 pins and the HP banks keep the A/B split clean.

SOM240 pin numbers are in the regenerated pin table (PR 8, commit 1423b81, `docs/hardware/k26-custom-carrier-io-table.md`).

Totals: 2 on bank 44, 11 on bank 64, 13 on bank 65. `drdy`/`motion` inputs should go on clock-capable pins for timestamp capture, as in PR 8.

## Rail loads (budget, not measured)

| Rail | Loads | Budget |
|---|---|---|
| 3V3_A (LDO) | ICM-45686, BMP384, ZED-F9P + active antenna | ~150 mA -> 300 mA+ LDO |
| 3V3_B (LDO) | BMI088, MS5611, ZED-F9P + active antenna | ~150 mA -> 300 mA+ LDO |
| 1V8_A (new) | VCCO bank 64, PMW3901 I/O path, OBST-A CAN VIO | ~50 mA |
| 1V8_B (new) | VCCO bank 65, ASM330LHHX I/O, INA228 I2C pull-ups, OBST-B CAN VIO | ~50 mA |
| 1.9 V (PMW3901) | PMW3901 core and I/O (its VDDIO may not be below VDD, which needs >= 1.8 V; schematic thread runs both at 1.9 V) | ~10 mA |
| 3.3 V main | MMC5983MA, ASM330LHHX, PMW3901, INA228, 6x INA226, 2x TMP117, I2C buffer, RM3100 | ~80 mA |
| 5 V main | 6 obstacle pods | ~12 W (2 W each, confirm with TI power calculator) |

GNSS dominates the A and B rails: up to 130 mA per ZED-F9P while acquiring (data sheet) plus about 20 mA per antenna. Each channel LDO
then burns about 0.3 W in a SOT-23-5, so its copper area matters.

## Schematic (as drawn)

Draft, 2026-12-21, `hw/carrier/sensors.kicad_sch`. Not reviewed, simulated or built. The INA228 and its
shunt are on `battery.kicad_sch`.

**Why ZED-F9P and not NEO-F9P.** GPS heading needs one receiver to act as a moving base. An ArduPilot forum thread on the NEO-F9P based
Here4 says u-blox's public NEO firmware does not support that, and u-blox's NEO release note does not mention it. ZED-F9P has an official
moving-base application note. It needs **L1/L2** antennas, not L1/L5.

| Topic | As drawn |
|---|---|
| GPS heading link | UART2 of each receiver crosses to the other through 1 k resistors. This is the only planned signal path between the A and B sensors besides ground |
| Antennas | SMA edge connectors, bias from VCC_RF through 15 ohm and 47 nH, 47 pF DC block, ESD diode |
| Chip selects | 10 k pull-up on every SPI sensor, so nothing answers while the FPGA is unconfigured |
| Dropped signals | `imu_a_rst_n`, `imu_b_rst_n` and `air_b_drdy` are not in the pin table any more, so their K26 pins stay open |
| MMC5983MA | Its interrupt pin floats until enabled, so `mag_drdy` has a 100 k pull-down. Data ready is active high |
| Off-board RM3100 | TCA9617A buffer on a 6-pin JST GH, 3.3 V supply through 47 ohm, so a shorted cable supply draws 70 mA at most. The cable carries ordinary I2C, not a differential signal: keep it short, use 100 kHz, and pair each line with ground. For a large aircraft use a CAN compass instead. The FPGA drives the buffer enable (`mag_buf_en`, bank 45), so it can disconnect a shorted cable and keep the onboard compass. A 4.7 k pull-down keeps the cable disconnected until the FPGA enables it |
| Baro B (MS5611) | SPI selected by tying PS to ground. The driver must read the factory calibration, start each conversion by command and apply the compensation formula, unlike BMP384 |
| 1.8 V bank supplies | One TPS628503 buck per bank (`V1V8_A` for bank 64, `V1V8_B` for bank 65), same circuit as the 3.3 V supply, enabled when `V3V3_IO` is good: calculated 1.777 to 1.829 V at 0.3 A, inside the K26 window of 1.764 to 1.854 V. Small LDOs were rejected: worst case 1.749 V (TLV75718) and 1.760 V (TPS7A2018 in SOT-23) |
| ASM330LHHX | Core 3.3 V, I/O 1.8 V directly from bank 65, no level shifter |
| PMW3901 | Core and I/O both at 1.9 V from a fixed TLV75719 (calculated 1.871 to 1.928 V). Its I/O supply may not be below its core supply, and the core needs at least 1.8 V, so a 1.8 V rail with tolerance is too low. Starts after the bank supply. `flow_rst_n` is pulled low until the FPGA drives it. SPI 2 MHz maximum |
| INA228 | Checked for 1.8 V I2C: input high is 1.2 V minimum, low 0.4 V maximum. 2.2 k pull-ups to `V1V8_B`. Address 0x40, on the FPGA bus only. Measured ahead of the arming switch, so the pack stays visible while disarmed |
| Battery shunt | Vishay WSBS8518L0500JK40, 50 uohm, 36 W, four-wire. If all 8 motors draw 40 A it sees 320 A: 16 mV and 5.1 W. At 60 A each, 480 A: 24 mV and 11.5 W. Use the INA228 40.96 mV range. The shunt is +/-5%, so current needs a one-time calibration stored by the FPGA. Value depends on the motor limits the owner confirms |
| Housekeeping I2C | INA226 0x41, 0x42, 0x44, 0x45, 0x46 (1V8_A), 0x47 (1V8_B), TMP117 0x48 (IMUs), 0x49 (power stage) |

The two IMUs and two barometers were also drawn separately in Flux by its agent, which checked the pins against the makers' data sheets.
Its wiring matches this sheet.

### Part changes on 2026-12-21

Stock was read from distributor pages, some of them cached. Check again before ordering.

| Was | Now | Why |
|---|---|---|
| DPS310 | DPS368, then MS561101BA03-50 | Infineon discontinued DPS310. Its DPS368 replacement had no DigiKey or Mouser stock and a 52 week lead time. MS5611 is another maker's part with stock at several authorized sellers. Different pinout and driver |
| PCA9615DP | TCA9617ADGKR | PCA9615 is obsolete. The new part is not differential |
| BMP390 | BMP384 | No BMP390 stock found. Same pinout |
| IIS2MDC | MMC5983MA | No stock at US sellers, 24 week lead time. Different pinout and registers |
| INA238 | INA226 | No stock found. Rail monitors only; the battery monitor stays INA228 |
| TPS62813 | TPS628503 | No stock found. Same 1% accuracy |
| TLV75519 | TLV75801, then TLV75719PDBVR | TLV75801 had no DigiKey stock. Fixed 1.9 V, so two resistors are gone |

### Open

- Stock risks are in [part status](k26-carrier-parts-status.md).
- Motor battery terminals and shunt footprint and mounting are not chosen. 320 A is more than one XT90 connector carries.
- Shunt stock and the exact ordering code were not checked with a distributor.
- Losing `V1V8_A` takes out optical flow and obstacle chain A. Losing `V1V8_B` takes out the third IMU, the battery monitor and chain B.
  Both supplies come from the same 5 V rail. Cover these cases in the hazard analysis.
- KiCad ERC has not been run.
- To confirm from data sheets: BMI088 supply capacitors, PMW3901 VREG capacitor (4.7 uF + 100 nF drawn), antenna bias values, ZED-F9P
  `V_USB` to ground when unused.
- Footprints still to be added: BMP384, BMI088, PMW3901.
- BMP384 against BMP390: same pinout, but chip ID and accuracy still have to be compared in the data sheet before the driver is written.
