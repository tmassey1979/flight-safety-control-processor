# Could a cheaper FPGA do the job? (comparison, 2026-12-22)

The owner asked whether any of SparkFun's cheaper FPGA boards could replace the K26. This page is a comparison only: the target stays the K26 (ADR 0002, ADR 0006).

## What the design needs

**Measured.** The existing RTL was synthesized with Yosys 0.72 (via sv2v), with no place and route, so the numbers are approximate:

| Block | Xilinx 7-series | Lattice ECP5 |
|---|---|---|
| Core (ingress, validator, snapshot, governor, supervisor, AXI regs) | 3,957 LUT, 1,787 FF | 4,094 LUT4, 1,787 FF |
| Motor mixer | 3,762 LUT, 1,412 FF, 35 DSP48 | 5,856 LUT4, 1,556 FF, 35 MULT18 |

**Not written yet. These are ESTIMATES, not synthesized:**

| Block | 7-series LUT | DSP |
|---|---|---|
| Estimator (quaternion attitude, 3-IMU vote, baro/range/GNSS fusion), time-shared multipliers | 6k to 12k | 10 to 30 |
| Position/velocity/attitude/rate loops and obstacle limiter | 4k to 8k | 10 to 20 |
| Mission, return home, terrain, waiver and link-loss logic, likely on a small soft CPU | 3k to 6k | 0 to 4 |
| Interfaces: SPI x6, I2C x3, UART x6, CAN-FD x2, DShot x8 (bidirectional), timestamps, watchdog | 12k to 15k | 0 |
| **Total with the measured blocks** | **about 33k to 50k** | **about 55 to 90** |

Memory: about 1 to 2 Mbit (terrain table 512 Kbit, mission, FIFOs). The pin plan has 114 signals; on a 3.3 V-only FPGA the current 1.8 V group would move to 3.3 V.

## Options

| Option | Logic / DSP / RAM | I/O | Price, stock | Fits? |
|---|---|---|---|---|
| Alchitry Cu V2 (iCE40-HX8K), SparkFun | 7.7k LUT4, no DSP, 128 Kbit | 79 @ 3.3 V | $59.99, in stock | **No.** The mixer alone nearly fills it, and it has no multipliers. |
| Alchitry Au V2 (XC7A35T), SparkFun | 20.8k LUT, 90 DSP, 1.8 Mbit | 104 | $149.99, out of stock | **No** for the full design: about 40 % of the logic estimate, and too few pins. |
| Alchitry Au+ (XC7A100T), SparkFun | 63.4k LUT, 240 DSP, 4.9 Mbit | about 100 | $324.95, in stock | **Logic yes**, but no processor (needs a companion computer), and it is a hobby board mounted on headers, not flight hardware. |
| Alchitry Pt V2 (XC7A100T), SparkFun | as above | 206 | $349.99, out of stock | Same as Au+, with enough pins. |
| ECP5 LFE5U-45F / 85F, chip-down | 44k / 84k LUT4 | up to 197+ | 45F about $45, out of stock (DigiKey expects mid-2027) | 85F yes; 45F marginal. Needs a full chip-down carrier. |
| Zynq-7020 module (e.g. Enclustra ZX3) | 53k LUT, 220 DSP, 4.9 Mbit, dual Cortex-A9 | SO-DIMM | about $585 (100 in stock) | Yes, and closest to the K26 split, but it costs more than the K26. |
| **K26 (current)** | 117k LUT, 1,248 DSP, 26 Mbit + 22 Mbit URAM, quad A53 + dual R5F | 3.3 V and 1.8 V | **$451.41 with connectors**; due 2027-02-18 | Yes, with large headroom (for the crewed lanes later). |

## What the K26's ARM cores do

Nothing in the flight path. Linux on the A53 handles the link to the app and the ground station (Ethernet). It loads the mission, waiver and terrain table into the PL before arming, writes logs, drives the video overlay (MSP over a PS UART) and handles updates. On an FPGA without a processor, a small companion computer (for example a Raspberry Pi Zero 2 W, about $15) would do this over SPI or UART.

## Cost of switching

- **RTL:** portable SystemVerilog, so it is mostly unchanged. On Artix-7 or Zynq-7000 the toolchain stays Vivado; ECP5 uses the open toolchain.
- **Pin plan:** the generator is written around the K26 board files. Regenerating for a new package is about a day.
- **Carrier board:** the biggest cost. The SOM240 connectors would go. A module or dev board needs a new mounting and connector scheme. Chip-down FPGA needs power sequencing, configuration flash and BGA layout: weeks of schematic and layout work, and another board spin.
- **Docs:** ADR 0002/0006 and the requirements would need revising.

## Conclusion

None of SparkFun's cheap boards can fly this design. The iCE40 and the Artix-7 35T are too small. The Artix-7 100T boards have enough logic, but they have no processor, are hobby dev boards rather than flight hardware, and save only about $100 to $125 against the K26, before adding a companion computer and redesigning the carrier. The only real argument for switching would be schedule: the Au+ is in stock now, while the K26 is due 2027-02-18. An Au+ could be bought as a **bench test platform** for the RTL before the K26 arrives, without changing the flight target.
