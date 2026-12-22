# K26 carrier: SOM connectors

Status: draft schematic, 2026-12-21, `hw/carrier/som.kicad_sch`. Not reviewed or built.

J2 (SOM240_1) and J3 (SOM240_2) are Samtec ADM6-60-01.5-L-4-0-A-TR, 240 pins each. This replaces
ADM6-60-01.5-L-4-2-A-TR, which DigiKey lists as obsolete with the -4-0-A part as the maker's recommended substitute. The footprint was
drawn for the old part. Before layout, compare it with Samtec's -4-0-A drawing and confirm with Samtec or AMD that the new part mates with the K26.

| Item | Choice | Why |
|---|---|---|
| PL signals | Taken from the [pin table](k26-custom-carrier-io-table.md) | One source for pins |
| Pod enables | `obst_pod_en[0]`, `[1]` drive chain A power and enable, `[3]`, `[4]` chain B. `[2]` and `[5]` (SOM240_2 C38, D22) stay open | The pods are [two daisy chains](k26-carrier-obstacle-sensing.md), not six separate feeds |
| VCCO banks 43, 44, 45 | `V3V3_IO` | HD banks, 3.3 V |
| Bank 66 VCCO, `VCC_BATT` | GND | Data sheet rule for unused supplies |
| Boot mode | 0010, QSPI. R40 to R42 (0R) pull MODE0, 2 and 3 low; MODE1 floats high | QSPI is on the SOM. Lift R41 for eMMC (0110) |
| PS I2C (MIO24/25) | PCA9306, 1.8 V to the 3.3 V `HK_I2C` bus | PS MIO is 1.8 V. Addresses 0x30-0x33, 0x50, 0x58, 0x68 and 0x70 are used on the SOM |
| 1.8 V PS I/O rail | TPS7A2018, enabled by `VCCOEN_PS_M2C` | Level shifters, Ethernet PHY I/O, JTAG and console |
| Ethernet, microSD | MIO 64 to 77, 44 to 51 and 26 | See [k26-carrier-ethernet-microsd.md](k26-carrier-ethernet-microsd.md) |
| JTAG | J4, 2x7, 2 mm, 1.8 V | Xilinx cable pinout |
| Linux console | J5, MIO36/37, 1.8 V | A 3.3 V USB serial cable can damage the SOM |
| Reset and status | Test points TP20 to TP28 | Bring-up |

The ESC pins go to the hardware motor gate, see [k26-carrier-motor-power.md](k26-carrier-motor-power.md).

## Checks

The checker finds no mismatch between the netlist and the pin table. The connector pinout comes from Antmicro's open
K26 board; its 205 PL pins match AMD's board file. The other pins were compared with the data sheet only where used.

## Open

- KiCad ERC has not been run.
- Compare the footprint and pin numbering with Samtec's drawing and AMD's mating rules before layout.
- HP banks 64 and 65 have separate supply pins (UG1091): `VCCO_HPC` (C44, D42) runs from `V1V8_A` and `VCCO_HPB` (A44, B42) from `V1V8_B`, for the third IMU, optical flow, battery monitor and obstacle buses. `VCCO_HPA` (bank 66) stays grounded. All drawn signals on these banks are connected.
- MIO 38 to 40 serve the video transmitter. MIO 41 to 43 are free.
- USB is not connected.
