# K26 lane board: interfaces and room to grow

Status: draft schematic, 2026-12-22, `interfaces`, `links` and `lanepower` sheets in `hw/carrier/`. Not reviewed, simulated or built.
Supports [k26-lane-board.md](k26-lane-board.md), section 1a: build the small uncrewed vehicle now, leave room for the larger one.

## Fitted on the small vehicle

| Block | As drawn |
|---|---|
| CAN-FD A and B | ISO1044BDR, isolated, 120 ohm split termination, Micro-Fit 4-pin. The `can_*_stby` pins stay open because this part has no standby input. Removing R350 (A) or R356 (B) makes the board listen-only |
| Obstacle buses | R206 (A) and R226 (B) connect transmit. Without them the transceiver input is held recessive, so the board can only listen |
| BMS | ISO1452DWR, isolated full-duplex RS-485. For a two-wire BMS, join Y to A and Z to B in the cable |
| Isolated supplies | One UCC12050DVER per port, so a fault on one cable stays there. 5 V for CAN, 3.3 V for RS-485 |
| Power board connector | J60, 2x20 pins, see below |
| Safety pilot receiver | J64: 5 V, ground, RX, TX, to `rc_rx` (bank 45) and `rc_tx` (bank 43) |
| Lane number | Resistors set lane 1 (001). `lane_id[2:0]` uses 001, 010 and 100, and an open wire reads 1, so one broken wire never reads as another lane |

J60: pins 1-2 5 V, 3-4 3.3 V, 5 to 19 (odd) `esc_cmd[0..7]`, 21 `esc_refresh`, 23 `PWRGD_PL`, 25 arm status, 27 emergency stop status,
29 1.8 V (bank B), 31/33/35 battery monitor bus, 36 `esc_telem`, one shared serial line from the motor controllers, 37/39 housekeeping I2C, the rest ground.
With no power board attached, both status inputs read 0: disarmed and stopped.

## Pads only, not fitted (red cross in the drawing)

| Block | As drawn |
|---|---|
| CCDL 0 and 1, voter links 0 to 3 | Six ISO1452DWR with six UCC12050DVER and Micro-Fit 6-pin connectors |
| Isolated 12 V converter | Traco TEP 75-4812WI for a 14S pack, TEP 75-7212WI for 28S, same half-brick. The pack voltage is not settled |
| Backup battery | 2S, LM74800 with two FETs. Calculated: on at 6.55 V, off at 6.02 V, blocked above 10.0 V. INA228 at 0x41 on the FPGA bus |
| 12 V ideal diode | LM74700 with one FET |

To use the converter, leave J1 off and change R1 to 787k, R2 to 178k and R5 to 143k, so the logic input runs from a 6 V backup.
Bank 66 shares the `V1V8_A` supply with bank 64, so losing that supply loses optical flow, obstacle bus A and all lane and voter links.

ISOW1432 and ISOW1044, which have built-in isolated power, were not used: no stock was found.

## Open

- The K26 connectors do not carry the FPGA `DONE` signal. `PWRGD_PL` only says the FPGA has power. The gate therefore has to rely on
  `esc_refresh` toggling, which only a configured FPGA can produce, plus the pull-downs.
- `esc_refresh` is a 500 Hz square wave. The gate is to block after 5 ms without an edge.
- Converter input range (18 to 75 V), pin positions and surge limit to be read from the Traco data sheet. Inrush into its input capacitors is not limited.
- Surge protection on the RS-485 and CAN cables is only checked for CAN.
- Footprints missing for the converter and LM74800.
- KiCad ERC has not been run.
