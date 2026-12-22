# K26 Custom Carrier: PL I/O Plan

**Status:** Proposed. First pin assignment for review by the carrier designer.
**Decision:** The project uses a **custom carrier** for the K26 SOM (owner decision, 2026-12-21).
**Pin table:** [k26-custom-carrier-io-table.md](k26-custom-carrier-io-table.md) (generated)
**Constraints:** [`hw/constraints/fscp_k26_custom_carrier_io.xdc`](../../hw/constraints/fscp_k26_custom_carrier_io.xdc) (generated)
**Generator:** [`hw/scripts/gen_k26_io_plan.py`](../../hw/scripts/gen_k26_io_plan.py)

> **Update 2026-12-21 (ADR 0007):** onboard ESCs are now in scope for the carrier. Their pins are **not** in this
> plan yet. They will be added as a reviewed "output authority" group once the carrier design defines the ESC
> interface and its hardware safe-state/arming interlocks (FSCP-S-005 revised, S-008, S-009).
>
> **Safety boundary (this revision):** This plan has no actuator, motor, ESC, PWM or servo outputs.
> Every output is either a sensor-bus control line (SPI clock, chip select, UART TX, CAN protocol TX, reset)
> or a status line to an external supervisor. It is a bench/prototype interface plan, not an aircraft
> interface control document.

## 1. What the K26 SOM offers the carrier

All counts come from AMD's K26 board file (`XilinxBoardStore/boards/Xilinx/k26c/1.4/part0_pins.xml`)
cross-referenced with AMD's SFVC784 package file. As a cross-check, all 67 pins that AMD's own K26
platform designs constrain (`Xilinx/kria-vitis-platforms`) fall in the bank type their I/O standard needs,
with no mismatches.

| Bank | Type | Voltage | Carrier-accessible pins | Best used for |
|---|---|---|---|---|
| 43, 44, 45 | HD (high-density) | up to 3.3 V | 24 + 24 + 21 = 69 | Slow sensor buses: SPI, UART, I2C, CAN/RS-485 transceiver logic, discretes |
| 64, 65, 66 | HP (high-performance) | up to 1.8 V | 42 + 42 + 32 = 116 | LVDS, MIPI CSI-2, fast parallel interfaces |
| 224 | GTH transceivers | — | 20 (4 lanes + reference clocks) | SGMII / 10G Ethernet, camera SerDes |

These match the K26 data sheet's 69 HD and 116 HP figures. Ethernet, USB, the debug UART and storage
use processor-side (PS) MIO/GTR pins, not the PL pins planned here.

## 2. What FSCP needs (from the interface architecture)

From [vehicle-sensor-and-interface-architecture.md](../architecture/vehicle-sensor-and-interface-architecture.md),
logical ports mapped to the smallest electrical interface that serves them:

| Logical port | Interface | PL pins | Bank |
|---|---|---|---|
| IMU_A / IMU_B | SPI + data-ready + reset | 6 + 6 | 43 / 44 |
| GNSS_A / GNSS_B | UART + PPS + reset | 4 + 4 | 43 / 44 |
| AIR_DATA_A / AIR_DATA_B | SPI + data-ready | 5 + 5 | 43 / 44 |
| PROPULSION_FEEDBACK, ENERGY (bus A / B) | CAN-FD transceiver (TX, RX, standby) | 3 + 3 | 43 / 44 |
| Monitored discretes | 8 inputs, split 4 / 4 | 8 | 43 / 44 |
| MAG_A | I2C + data-ready | 3 | 45 |
| ENERGY_MONITOR (BMS) | RS-485 transceiver (TX, RX, DE) | 3 | 45 |
| External supervisor | heartbeat out, fault out, watchdog-OK in | 3 | 45 |
| Time reference | independent PPS input | 1 | 45 |
| **Total** | | **54 of 69 HD** | 15 HD spare |

## 3. Assignment rules (enforced by the generator)

1. **Redundant A/B channels are on different banks.** Everything for channel A is in bank 43, everything
   for B in bank 44. A single bank VCCO or I/O fault cannot remove both IMUs, both GNSS receivers, both
   air-data sources or both CAN buses. Both banks are on the same SOM and connector, so this is
   **not** full independence (FSCP-S-007). Separate SOMs or computers would be needed for that.
2. **Timing-capture inputs use global-clock-capable (HDGC) pins:** IMU data-ready, GNSS PPS, and the
   reference PPS. This lets the fabric timestamp them with minimal, fixed skew (FSCP-SYS-001).
3. **3.3 V only on HD banks** (LVCMOS33). No 3.3 V signal touches an HP bank.
4. **No actuator signals.** The generator rejects port names that look like motor/ESC/PWM/servo outputs.
5. **No pin is used twice.** Every pin is checked against the SOM's carrier-accessible list.

The generator fails if any rule is broken. It was tested by deliberately placing an A and a B channel in
the same bank, and it rejected that.

## 4. Reserved, not yet assigned

| Resource | Reserved for | Why not assigned yet |
|---|---|---|
| Bank 66 (HP, 32 pins) | Up to 2 × 4-lane MIPI CSI-2 cameras (10 pins each) | Camera count, resolution and frame rate are open (interface doc §9.7). VCCO depends on the D-PHY configuration |
| Banks 64, 65 (HP, 84 pins) | LVDS radar/LiDAR links, future high-speed sensors | Sensor models not selected |
| GTH bank 224 | SGMII/10G Ethernet for LiDAR/radar, or camera SerDes | Choice depends on the perception sensors |
| 15 spare HD pins | Growth (e.g. a third IMU, more discretes) | Kept free on purpose |

## 5. Carrier design notes

These come from the plan. They must be confirmed against AMD UG1091 (*Kria SOM Carrier Card Design Guide*)
by whoever designs the carrier.

- **VCCO:** banks 43, 44 and 45 need 3.3 V supplied by the carrier. HP bank VCCO (≤ 1.8 V) is set later,
  per the interfaces chosen for §4.
- **Fail-safe status lines:** put external pull-downs on `sup_heartbeat` and `sup_fault_n`. An
  unconfigured or reset FPGA then reads as "faulted / no heartbeat" at the external watchdog, never as
  "healthy" (FSCP-S-001). `ext_wdt_ok` and the discretes have internal pull-downs, so an open wire reads
  as "not OK".
- **External watchdog:** `sup_heartbeat` / `sup_fault_n` / `ext_wdt_ok` exist so that an off-SOM
  watchdog with its own clock and supply can observe FSCP. This addresses the documented limit that
  `fscp_supervisor` shares clock, power and silicon with what it monitors (FSCP-S-002, FSCP-S-007).
- **Transceivers and isolation:** CAN-FD and RS-485 use external transceivers. GNSS and sensor links
  may need level shifting or isolation, depending on the parts chosen. The FPGA pins carry 3.3 V logic only.
- **CAN-FD:** the PS CAN controllers are CAN 2.0 only, so CAN-FD needs a PL controller. These buses carry
  **feedback only**. Their TX pin exists because CAN needs it for acknowledgements and frames, not for
  propulsion commands.
- **I2C:** `mag_scl` / `mag_sda` are open-drain and need external pull-ups.

## 6. What this plan does not yet cover

- The top-level RTL with these ports (SPI/UART/I2C/CAN-FD controllers feeding `fscp_core`'s stream port)
  is not written yet.
- Vivado has not checked this XDC (I/O DRC, SSO analysis). Run the I/O planning DRC before layout.
- Commercial vs industrial SOM: AMD's k26c and k26i board files (v1.4) have an identical SOM240-to-package
  pin map (checked), so this plan applies to either. The Vivado part differs: `xck26-sfvc784-2LV-c` or
  `xck26-sfvc784-2LVI-i`.
- Final voltages, termination, connectors, harnessing and EMC design are carrier-design tasks.

## 7. Regenerating

```bash
# AMD board file (Apache-2.0) and package file are inputs, not committed.
git clone --depth 1 https://github.com/Xilinx/XilinxBoardStore
curl -O https://www.xilinx.com/support/packagefiles/zuppackages/xczu5evsfvc784pkg.txt
python -I hw/scripts/gen_k26_io_plan.py XilinxBoardStore/boards/Xilinx/k26c/1.4/part0_pins.xml xczu5evsfvc784pkg.txt
```

## Sources

- AMD K26 board files: https://github.com/Xilinx/XilinxBoardStore (`boards/Xilinx/k26c/1.4`)
- AMD Zynq UltraScale+ SFVC784 package file: https://www.xilinx.com/support/packagefiles/zuppackages/xczu5evsfvc784pkg.txt
- AMD Kria platform XDCs used for cross-check: https://github.com/Xilinx/kria-vitis-platforms
- AMD UG1091, Kria SOM Carrier Card Design Guide: https://docs.amd.com/r/en-US/ug1091-carrier-card-design
- AMD DS987, K26 SOM Data Sheet: https://docs.amd.com/r/en-US/ds987-k26-som

## Update 2026-12-21: flight sensors added for PL flight control (ADR 0009, ADR 0010)

The FPGA now flies the vehicle (ADR 0010), so the carrier thread routed all flight sensors to the PL (PR 10, `docs/hardware/k26-carrier-sensors.md`). The generator now allocates a second group, `NEW_SIGNALS`, **after** the original signals, so no earlier pin moved:

- Bank 44: BMI088 second chip select and gyro data-ready (`imu_b_cs2_n` AB14, `imu_b_drdy2` AB15 on the HDGC P pin).
- HP bank 64 (channel A, VCCO 1.8 V, LVCMOS18): PMW3901 optical flow SPI, obstacle CAN-FD bus OBST-A, and pod enables 0 to 2.
- HP bank 65 (channel B, VCCO 1.8 V, LVCMOS18): ASM330LHHX IMU_C SPI, obstacle CAN-FD bus OBST-B, pod enables 3 to 5, and the INA228 battery-monitor I2C.
- The data-ready and motion inputs are on clock-capable pins (`_GC_`/`HDGC`).
- `imu_a_rst_n`, `imu_b_rst_n` and `air_b_drdy` are no longer used. Their pins stay spare, and they are reserved so the allocation stays stable.
- Bank 45 spares are reserved for the ESC output group. That group will be added as a separate reviewed output-authority group (ADR 0007).

Still to check in Vivado: the I/O planning DRC, and the 1.8 V I/O levels of each part against its data sheet.

## Update 2026-12-21: lane-board pins for the crewed three-lane architecture (ADR 0012)

A third allocation phase (`LANE_SIGNALS`) puts the lane-board group on HP bank 66 (VCCO 1.8 V). No earlier pin moved.

- Two cross-channel links, `ccdl0_*` and `ccdl1_*`. Each is an LVDS TX pair and an RX pair on whole IO pairs, with 100 ohm on-die termination on the RX pairs. They run through isolated LVDS buffers on the lane board.
- Four voter links: `vote_tx[0:3]` and `vote_rx[0:3]`, at LVCMOS18, into isolated RS-485 transceivers.
- Lane-identity straps: `lane_id[1:0]`.

On crewed builds, `obst_can_*_tx/stby` and `obst_pod_en` are unused, because lanes listen only. ESC outputs exist only on the subscale build. The CCDL protocol and the voter frame format are defined with the lane RTL.

Revised the same day, on the carrier thread's proposal:
- **The CCDL is now isolated full-duplex RS-485 (ISO1452), not LVDS.** The ADN4654 output is undefined when the other lane is unpowered, and the fail-safe ADN4655 is nearly out of stock. `ccdl0_tx`/`ccdl0_rx`/`ccdl1_tx`/`ccdl1_rx` are now single-ended LVCMOS18 on the former `_p` pins (C3, D7, D4, C6). The `_n` pins are held as spares, so going back to LVDS needs no re-pinning. The CCDL budget is about 2 to 4 Mbit/s per direction (1 kHz frames of a few hundred bytes), well inside the ISO1452's 50 Mbit/s. The link will run at 12.5 or 25 Mbit/s.
- **`lane_id[2]` added (SOM240_1_A9, pin G6) for odd parity.** The straps are pulled up and tied to ground in the harness, so an open wire reads 1. Only 001 (lane 1), 010 (lane 2) and 100 (lane 3) are accepted. Any other code, including 111 for all wires open, holds the lane out of the vote.

## Update 2026-12-22: output-authority group for the subscale vehicle (ADR 0007, ADR 0013)

The owner chose to build the subscale vehicle first (ADR 0013), so the output-authority group is now assigned. It is phase 4 on bank 45 (3.3 V), and no earlier pin moved.

- `esc_cmd[0:7]`: one DShot output per motor, for 4, 6 or 8 motors. Unused channels stay low.
- `esc_refresh`: a heartbeat toggle. The carrier's hardware output gate passes `esc_cmd` only while `esc_refresh` keeps toggling, and only when the arm switch and emergency stop allow it in hardware. If the FPGA is unconfigured, hung or held in reset, the outputs are blocked.
- The FPGA reads the gate state back: arm on `disc_in[0]` and emergency stop on `disc_in[1]`. It never controls the gate directly.
- Carrier requirement: put pull-downs on the `esc_cmd` and `esc_refresh` gate inputs, and make the gate default to blocked. HD-bank pins can float or be pulled up while the FPGA is configuring.
- The generator rule now allows actuator outputs only inside this group, and only on bank 45.

Bank 45 has one free pin left.

## Update 2026-12-22: safety-pilot RC receiver

Phase 5, requested by the carrier thread. No earlier pin moved.

- `rc_rx` is bank 45, SOM240_1_B22, pin D11. It carries CRSF/ExpressLRS UART at 420 kbaud.
- `rc_tx` is bank 43, SOM240_2_B49, pin AB11. It carries optional telemetry back to the receiver.

The PL treats the RC sticks as pilot setpoint requests, which go through the governor (FSCP-F-013). The hardware RC kill is a separate receiver channel wired straight into the emergency-cut loop, with no PL pin. Bank 45 is now full, and bank 43 has 2 pins left. The subscale design point is 6S with 40 A per ESC channel (carrier PR 10).

## Update 2026-12-22: ESC telemetry and the output gate

- `esc_telem` is an input on bank 43 (phase 6, no earlier pin moved). It carries the shared AM32 telemetry line: the PL addresses one ESC at a time with the DShot telemetry bit, and that ESC answers at 115200 baud. Before arming, the PL checks that telemetry comes back from exactly the configured channels, and from no others (F-011, S-008).
- The FPGA DONE signal is not on the K26 connectors. The carrier's gate is therefore: `esc_refresh` toggling AND `PWRGD_PL` AND the hardware arming loop. This is sufficient, because only a configured, running FPGA can make `esc_refresh` toggle.

## Update 2026-12-22: backup pilot receiver (915 MHz)

`rc2_rx` is a CRSF input from the 915 MHz backup receiver, on bank 43 (phase 7). No earlier pin moved, and bank 43 is now full. The backup receiver's kill output goes straight to the hardware kill stage and has no PL pin. Switchover is done in the PL: the primary link (`rc_rx`) has priority while it is healthy. The backup takes control when the primary is lost, or when the backup pilot sets the take-over switch. The mission link-loss behaviour (F-015) starts only when both links are lost.

## Update 2026-12-22: gate and arming details from the schematic thread

- `esc_cmd[0:7]` are now **inout**. The output gate is a two-way bus switch, so bidirectional DShot replies (eRPM) come back on the same wire. `esc_telem` stays assigned but is not connected unless the final ESC has a telemetry pin. No pin moved.
- Discrete inputs are active high and read 0 with no power board:

  | Input | Meaning |
  |---|---|
  | `disc_in[0]` | armed |
  | `disc_in[1]` | arming plug and stop switch closed |
  | `disc_in[2]` | radio kill latched |
  | `disc_in[3]` | kill receiver 1 healthy and not in kill |
  | `disc_in[4]` | kill receiver 2 healthy and not in kill |

- ESC power arrives about 0.35 s after `disc_in[0]` rises. The PL holds `esc_cmd` low for 0.5 s after that edge. It then sends zero-throttle DShot until the ESCs have armed, before any throttle.
- The refresh detector restarts only on rising edges of `esc_refresh`, nominally 5 ms (estimated 4.4 to 5.6 ms). At 500 Hz the rising edges are 2 ms apart. Two missed toggles give a gap of at most 4 ms, so the gate stays open. After 3 consecutive overruns the PL stops toggling, and the gate closes 4.4 to 5.6 ms after the last rising edge. This matches section 3b of the flight-control doc.
- Battery shunt is 0.1 milliohm (was 0.05), so the INA228 current LSB doubles. The range is still 40.96 mV, which is about 410 A full scale.
