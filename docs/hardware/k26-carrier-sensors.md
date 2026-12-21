# K26 carrier: sensor selection

Status: selected 2026-12-21 at Terry's request ("pick out all of those sensors now"). Every part is subject to a stock and price check before layout. Driver support was checked against ArduPilot `master` source (`libraries/AP_*`) on 2026-12-21.

Principles:
- Redundant channels use **different vendors** (dissimilar redundancy), so one silicon bug or vibration resonance can't hit both.
- Channel A sensors sit on PL bank 43, channel B on bank 44, shared ones on bank 45 (PR 8 pin plan). These are the FSCP-validated sensors.
- Extra sensors that ArduPilot uses but the FSCP does not yet validate go on **PS MIO** SPI/I2C, read by Linux directly. They can move into the PL pin plan later.

## Selected parts

| # | Function | Part | Bus / pins | ArduPilot driver | Why this part |
|---|---|---|---|---|---|
| 1 | IMU A | TDK **ICM-45686** | SPI, `imu_a_*` (bank 43) | `AP_InertialSensor_Invensensev3` | Current TDK flagship, low noise, used on recent flight controllers |
| 2 | IMU B | Bosch **BMI088** | SPI, `imu_b_*` (bank 44) **+2 pins** | `AP_InertialSensor_BMI088` | Different vendor, high vibration robustness, separate accel and gyro dies |
| 3 | IMU C (third vote) | ST **ASM330LHHX** | SPI on PS MIO | `AP_InertialSensor_ASM330` | Third vendor, automotive grade; gives 2-of-3 voting |
| 4 | Baro A | Bosch **BMP390** | SPI, `air_a_*` (bank 43) | `AP_Baro_BMP388` (handles BMP390) | Low noise, widely flown |
| 5 | Baro B | Infineon **DPS310** | SPI, `air_b_*` (bank 44) | `AP_Baro_DPS280` (handles DPS310) | Different vendor |
| 6 | GNSS A | u-blox **NEO-F9P** | UART + PPS, `gnss_a_*` | u-blox driver (`AP_GPS`) | Dual-band, RTK capable |
| 7 | GNSS B | u-blox **NEO-F9P** | UART + PPS, `gnss_b_*` | u-blox driver, moving-baseline mode | With A gives **GPS yaw**, so heading doesn't depend on the magnetometer next to 8 motor drives. Needs two antennas >= 30 cm apart (on arms) |
| 8 | Magnetometer (onboard) | ST **IIS2MDC** | I2C, `mag_*` (bank 45) | `AP_Compass_IIS2MDC` | Small, supported; expected to be noisy near the power stage |
| 9 | Magnetometer (off-board) | PNI **RM3100** on a cable/mast | I2C connector on the same bus (through an I2C buffer) | `AP_Compass_RM3100` | Best-in-class mag, mounted away from motor currents |
| 10 | Downward rangefinder | ST **VL53L1X** | I2C on PS MIO | `AP_RangeFinder_VL53L1X` | Up to ~4 m, for landing and low hover; needs a window in the bottom of the board/frame |
| 11 | Optical flow | PixArt **PMW3901** with lens | SPI on PS MIO | `AP_OpticalFlow_Pixart` | GPS-denied position hold together with the rangefinder; faces down |
| 12 | Battery voltage/current | TI **INA228** + bus shunt | I2C on PS MIO | `AP_BattMonitor_INA2xx` (INA228) | 85 V common mode, 20-bit, fine for up to 8S |
| 13 | Rail monitors (5 V, 3.3 V, 3V3_A, 3V3_B) | TI **INA238** x4 | I2C on PS MIO | (Linux hwmon; ArduPilot supports INA238 too) | Power management telemetry for FSCP/Linux |
| 14 | Board temperature | TI **TMP117** x2 (near IMUs, near power stage) | I2C on PS MIO | Linux IIO/hwmon | +/-0.1 C; IMU temperature calibration reference and thermal derate |
| 15 | Motor telemetry | per-ESC MCU (AM32) current, temperature, RPM | to K26 over CAN-FD / DShot telemetry | `AP_ESC_Telem` | Comes with the motor drives, no extra part |

Not included, on purpose: airspeed sensor (a multirotor has no use for a pitot; can be added on the I2C connector later), humidity, and a heated IMU enclosure (can be revisited after vibration tests).

## Pin plan changes (for the pin generator / PR 8 follow-up)

- **BMI088 needs two chip selects and two interrupts.** Add `imu_b_cs2_n` and `imu_b_drdy2` on bank 44's two spare HD pins (AB15, AB14). That leaves bank 44 with no spares.
- New PS MIO buses (not PL pins): one SPI (IMU C, optical flow, 2 chip selects) and one I2C (rangefinder, INA228, 4x INA238, 2x TMP117). Exact MIO pins to be chosen in the schematic from the SOM240 MIO map.
- The off-board RM3100 shares `mag_*` through an I2C buffer (PCA9615 differential or similar) for a long cable.

## Rail loads (budget, not measured)

| Rail | Loads | Budget |
|---|---|---|
| 3V3_A (LDO) | ICM-45686, BMP390, NEO-F9P + active antenna | ~150 mA -> use a 300 mA+ LDO |
| 3V3_B (LDO) | BMI088, DPS310, NEO-F9P + active antenna | ~150 mA -> use a 300 mA+ LDO |
| 3.3 V main | IIS2MDC, ASM330LHHX, VL53L1X, PMW3901, INA228, 4x INA238, 2x TMP117, I2C buffer, off-board RM3100 | ~80 mA added |

GNSS dominates: about 70 mA per NEO-F9P plus about 20 mA per active antenna. Check the data sheets for final numbers in the schematic.
