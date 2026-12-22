# Hardware documents

| Document | What it covers |
|---|---|
| [k26-platform-baseline.md](k26-platform-baseline.md) | K26 SOM platform baseline |
| [k26-carrier-architecture.md](k26-carrier-architecture.md) | Custom carrier architecture: power management, onboard sensors, 8-channel motor drive, safe-state gate, arming loop, candidate parts |
| [k26-lane-board.md](k26-lane-board.md) | Crewed lane board (built 3x): per-lane sensors, isolated lane power, CCDL and voter links, bank 66 pins |
| [k26-carrier-sensors.md](k26-carrier-sensors.md) | Selected sensor parts, new FPGA pins and rail budget |
| [k26-carrier-obstacle-sensing.md](k26-carrier-obstacle-sensing.md) | Radar + ToF obstacle pods on two CAN-FD buses read by the PL |
| [k26-carrier-power-block.md](k26-carrier-power-block.md) | Logic power block: parts, reasons, power-up sequence, open items (schematic in `hw/carrier/`) |
| [k26-carrier-som-connectors.md](k26-carrier-som-connectors.md) | K26 connector sheet: boot mode, level shifting, JTAG, console, open items |
| [k26-carrier-ethernet-microsd.md](k26-carrier-ethernet-microsd.md) | Ethernet port and microSD slot: parts, MIO pins, straps, open items |
| [k26-carrier-interfaces.md](k26-carrier-interfaces.md) | CAN, BMS, power board connector, safety pilot receiver, and the circuits left unfitted for the larger vehicle |
| [k26-carrier-motor-power.md](k26-carrier-motor-power.md) | Motor signal gate, arming, radio kill, motor controller connectors, video supply and the power distribution board |
| [k26-carrier-parts-status.md](k26-carrier-parts-status.md) | Production status and stock of the carrier parts, and which need replacing |
| [k26-custom-carrier-io-plan.md](k26-custom-carrier-io-plan.md) | PL pin plan and the rules behind it (generated) |
| [k26-custom-carrier-io-table.md](k26-custom-carrier-io-table.md) | PL pin table (generated, do not edit by hand) |

Decisions behind these: ADR 0006 (custom carrier), ADR 0007 (onboard ESCs), ADR 0009 (motor drive, power stage, sensors), ADR 0010 (FPGA flies the vehicle; supersedes ADR 0008). See [`docs/decisions/`](../decisions/README.md).
