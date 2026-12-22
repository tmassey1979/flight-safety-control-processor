# K26 carrier schematic (KiCad)

Open `k26-carrier.kicad_pro` in KiCad 7 or newer. Status: draft. Not reviewed, simulated or built.

| Sheet | Contents | Notes |
|---|---|---|
| `power.kicad_sch` | Logic power and rail monitors | `docs/hardware/k26-carrier-power-block.md` |
| `som.kicad_sch` | Both K26 connectors, boot straps, I2C level shift, JTAG, console | `docs/hardware/k26-carrier-som-connectors.md` |
| `io.kicad_sch` | Gigabit Ethernet, microSD | `docs/hardware/k26-carrier-ethernet-microsd.md` |
| `sensors.kicad_sch` | IMUs, barometers, GNSS, magnetometers, optical flow, board temperature, 1.8 V bank supply | `docs/hardware/k26-carrier-sensors.md` |
| `pods.kicad_sch` | Two daisy-chain ports for the radar pods: CAN-FD, switched 5 V, enable | `docs/hardware/k26-carrier-obstacle-sensing.md` |
| `motors.kicad_sch` | Motor signal gate, arming logic, power board and motor controller connectors, controller current | `docs/hardware/k26-carrier-motor-power.md` |
| `radio.kicad_sch` | Two hardware radio kill decoders, backup receiver, video supply and serial | `docs/hardware/k26-carrier-motor-power.md` |
| `interfaces.kicad_sch` | Isolated CAN-FD A and B, isolated RS-485 for the BMS, safety pilot receiver | `docs/hardware/k26-carrier-interfaces.md` |
| `links.kicad_sch` | Lane links, voter links, lane number. Not fitted on the small vehicle, except the lane number straps | `docs/hardware/k26-carrier-interfaces.md` |
| `lanepower.kicad_sch` | Isolated converter and backup battery. Not fitted on the small vehicle | `docs/hardware/k26-carrier-interfaces.md` |

`power-board/` is a second KiCad project for the separate power distribution board: battery inputs and monitor, arming plug, stop switch and the two motor
power switches (`docs/hardware/k26-carrier-motor-power.md`). It uses the symbols in this folder.
Parts with a red cross in the drawing have pads but are not fitted on the small vehicle.

The sheets are generated, so change `gen_schematic.py` rather than the drawings:

```
python3 gen_schematic.py .
kicad-cli sch export netlist -o /tmp/n.net k26-carrier.kicad_sch
kicad-cli sch export netlist -o /tmp/p.net power-board/k26-power-board.kicad_sch
python3 check_schematic.py /tmp/n.net /tmp/p.net
python3 sim_arming.py /tmp/n.net /tmp/p.net
```

PL pins are read from `docs/hardware/k26-custom-carrier-io-table.md`, so the schematic follows the pin plan.

`check_schematic.py` compares key IC pins with the datasheet pinouts and the K26 connector with the pin table, looks for
single-pin nets and I2C address clashes, and recalculates the protection thresholds and the 3.3 V window. It does not
replace KiCad's ERC.

ERC result, 2026-12-22, with KiCad 9.0.8 on both projects: **no errors**. Remaining warnings: 841 say the KiCad 7 symbols differ from the version 9
libraries, 9 are K26 pins with a planned signal and nothing connected yet, and one footprint was renamed in KiCad 9 (U27). KiCad 7 has no command-line
ERC. With version 8 or newer:

```
kicad-cli sch erc --severity-all k26-carrier.kicad_sch
kicad-cli sch erc --severity-all power-board/k26-power-board.kicad_sch
```

`sim_arming.py` steps the gate, arming and radio kill logic from the netlists at three timing tolerances. It is a logic model, not a circuit simulation.

## Third-party data

`som240_pins.csv` and the footprints in `carrier.pretty/` are derived from Antmicro's `kria-k26-devboard`
(commit 9ead4df, Apache-2.0, see `carrier.pretty/LICENSE-Apache-2.0.txt`). Changes: two signals renamed to their K26
names (HDA04, HDA09), the level shifter footprint renamed, and the 3D model links removed.
