# K26 carrier: logic power block

Status: draft schematic, 2026-12-21, in `hw/carrier/`. Not reviewed, simulated or built. Supports ADR 0009 item 6.
Assumed, not confirmed by the owner: battery up to 6S (25.2 V). Logic power only; the motor bus is on the power distribution board, which also feeds J1 through a 15 A fuse.
The video supply branches off `VBAT_RAW` with its own fuse, see [k26-carrier-motor-power.md](k26-carrier-motor-power.md).

## Chain and parts

`battery -> fuse, TVS -> reverse FET + eFuse -> VBAT_LOGIC -> 5 V buck -> SOM / 3.3 V buck / sensor LDOs / aux switch`

| Function | Part | Why |
|---|---|---|
| Surge clamp | SMCJ33CA | 33 V standoff, above 25.2 V. Bidirectional, because a one-way TVS would conduct if the battery were reversed |
| eFuse, reverse protection | TPS26630RGER + CSD19537Q3 (100 V) + BSS138 | One 60 V part covers current limit, inrush, overvoltage and reverse battery, so the separate ideal-diode chip is dropped. Set to 4.9 A, on at 10.4 V, cut off at 29.9 V, auto-retry |
| 5 V buck | LM5148RGYR + 2x CSD18563Q5A | Values from TI's 5 V, 10 A, 440 kHz datasheet design, in forced PWM. Different FETs from TI's (60 V, not 80 V) |
| 3.3 V I/O buck | TPS628503QDRLRQ1 | 1% in forced PWM. Calculated 3.251 to 3.360 V at 3 A, inside the K26 window of 3.234 to 3.399 V. Replaces TPS62813QWRWYRQ1, which was out of stock. Soft start is internal. TPS628503DRLR has the same pinout as a second source. TPS62827A was rejected (5.5 V maximum input), TPS62132 too (about -2.3% / +2.8% at light load) |
| Sensor rails A, B | 2x TPS7A2033PDBVR | 300 mA each against a budget of about 150 mA. Separate parts, so one channel's fault does not take the other |
| 5 V aux | TPS2553DBVR | About 1.3 A limit, so a peripheral short does not pull down the SOM supply |
| Rail monitors | 4x INA226AIDGSR | Replaces INA238, which had no stock. Same pinout and address pins, different registers, 36 V maximum, so only for these low-voltage rails. I2C 0x41 (SOM 5 V), 0x44 (3.3 V), 0x45 (3V3_A), 0x42 (3V3_B). 0x40 is kept for the battery INA228 |
| Connector, shunts, inductors | XT30UPB-M; 4 mohm KRL2012E-M-R004-F-T5; 5 mohm WSLP25125L000FEA; 20 mohm PRL1632-R020-F-T1; 0.47 uH XGL5020-471MEC | Chosen for stock on 2026-12-21. XT30U-M is a cable plug, so the board version replaces it. XGL5020 also serves the two 1.8 V bucks |

## Sequence (K26 data sheet)

1. eFuse good enables the 5 V buck.
2. 5 V good releases `PWROFF_C2M_L`, so the SOM starts only with 5 V in range.
3. The SOM raises `VCCOEN_PL_M2C`, which enables 3.3 V I/O.
4. 3.3 V good enables the sensor LDOs. Sensors therefore never drive unpowered K26 pins.

3.3 V good also starts the two 1.8 V bank supplies `V1V8_A` and `V1V8_B` (TPS628503, on the sensor sheet, monitors at 0x46 and 0x47).
`V5_BUCK` feeds two obstacle chains, about 2.4 A average in total and limited to 2.5 A each, out of the buck's 10 A. The K26's own 5 V
load must be measured against that. At a 10.4 V battery the 4.9 A eFuse passes about 51 W in total.

`V3V3_IO` also feeds the Ethernet PHY regulators (about 245 mA) and the microSD card (limited to about 0.6 A).

## Open

- KiCad ERC, loop stability, thermal and TVS clamp checks have not been done. Datasheet values were read by tool: re-check at review.
- Fuse part and interrupt rating, C6 and most small passives have no part number yet.
- Footprints missing for U2, U3, L1, L2, L12, L13, R10 and F1.
- 3.3 V buck heat: the small SOT-583 package has to carry the 3 A design load. Estimate it from the real load and check copper area at layout.
- Stock and status: [k26-carrier-parts-status.md](k26-carrier-parts-status.md).

## Settled from the K26 data sheet

- `PWROFF_C2M_L` has its 10 k pull-up to 5 V on the SOM, so the carrier fits none.
- PS MIO is 1.8 V and powered by the SOM. The 3.3 V monitor I2C bus reaches it through a PCA9306 level shifter, see
  [k26-carrier-som-connectors.md](k26-carrier-som-connectors.md).
- `VCC_BATT` is tied to GND because no battery-backed key or clock is used.
