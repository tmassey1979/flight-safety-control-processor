# K26 carrier: Ethernet and microSD

Status: draft schematic, 2026-12-21, `hw/carrier/io.kicad_sch`. Not reviewed, simulated or built.
Owner decision, 2026-12-21: one Ethernet port and one microSD slot, to load software and store logs. No USB for now.

## Parts

| Function | Part | Why |
|---|---|---|
| Ethernet PHY | DP83867CRRGZR, RGMII to PS GEM3 | Same PHY family and MDIO address (1) as AMD's KV260, so Linux and U-Boot support exists |
| PHY clock | ECS-2520MV-250-CN-TR, 25 MHz at 1.8 V | A 1.8 V clock can drive X_I directly |
| PHY supplies | TLV75725 (2.5 V), TLV75710 (1.0 V) from `V3V3_IO`; 1.8 V I/O from `V1V8_PS` | Datasheet load 137 mA, 108 mA and 24 mA. `VDDA1P8` stays open (two-supply mode) |
| RJ45 with magnetics | Pulse JK0654219NL | Four separate centre taps, which TI requires |
| SD level shifter | NVT4858HKZ | 1.8 V MIO to 3.3 V card, with pull-ups and ESD protection built in |
| Card socket | Hirose DM3AT-SF-PEJM5 | Push-push, card-detect switch |
| Card power | TPS2553DBVR, calculated limit about 0.6 A | A shorted card does not pull down `V3V3_IO`. Software can power-cycle the card |

## K26 pins

| PS MIO | Use |
|---|---|
| 64 to 77 | GEM3 RGMII and MDIO |
| 45 to 51 | SD1: card detect, data, command, clock |
| 44 | PHY reset, active low (KV260 uses 38) |
| 26 | Card power enable, on by default |

MIO 38 to 43 (SPI0) are free since the third IMU and optical flow moved to PL pins, and MIO 52 to 63 stay free for USB.

Device tree differences from KV260: PHY reset on GPIO 44, card power on GPIO 26. Keep `no-1-8-v`, because the card
runs at 3.3 V only (high speed, up to 25 MB/s). The board still boots from the SOM's QSPI; U-Boot can then load Linux
from the card.

## Straps

RX_D0 is in mode 2 (10 k / 2.49 k) for address 1. RX_CTRL is in mode 3 (5.76 k / 2.49 k), which this PHY needs for
autonegotiation. Both match Antmicro's K26 board.

## Checks

The checker compares PHY, jack, level shifter, socket, regulator and K26 pins with separately typed tables. PHY pins agree
between Antmicro's board and the Flux/LCSC part. The jack pinout comes from KiCad's library only.

## Open

- KiCad ERC has not been run. The jack pinout and the level shifter footprint need checking against the makers' drawings.
- The jack and PHY are 0 to 70 C parts. An industrial-temperature build needs DP83867IRRGZ and a different jack.
- TI's guide gives no power-up order for two-supply mode. Here 1.8 V rises before 2.5 V and 1.0 V: confirm at review.
- RGMII pairs and lengths, and 100 ohm Ethernet pairs, are layout rules still to be written.
- Both connectors can work loose under vibration. Logs should also go to a second place, and a card retainer is worth adding.
