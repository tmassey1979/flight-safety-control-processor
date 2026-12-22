# K26 carrier schematic (KiCad)

Open `k26-carrier.kicad_pro` in KiCad 7 or newer. Status: draft. Not reviewed, simulated or built.

| Sheet | Contents | Notes |
|---|---|---|
| `power.kicad_sch` | Logic power and rail monitors | `docs/hardware/k26-carrier-power-block.md` |
| `som.kicad_sch` | Both K26 connectors, boot straps, I2C level shift, JTAG, console | `docs/hardware/k26-carrier-som-connectors.md` |
| `io.kicad_sch` | Gigabit Ethernet, microSD | `docs/hardware/k26-carrier-ethernet-microsd.md` |
| `sensors.kicad_sch` | IMUs, barometers, GNSS, magnetometers, optical flow, board temperature, 1.8 V bank supply | `docs/hardware/k26-carrier-sensors.md` |
| `pods.kicad_sch` | Two daisy-chain ports for the radar pods: CAN-FD, switched 5 V, enable | `docs/hardware/k26-carrier-obstacle-sensing.md` |
| `battery.kicad_sch` | Motor battery terminals, shunt, INA228 battery monitor | `docs/hardware/k26-carrier-sensors.md` |
| `interfaces.kicad_sch` | Isolated CAN-FD A and B, isolated RS-485 for the BMS, power board connector, safety pilot receiver | `docs/hardware/k26-carrier-interfaces.md` |
| `links.kicad_sch` | Lane links, voter links, lane number. Not fitted on the small vehicle, except the lane number straps | `docs/hardware/k26-carrier-interfaces.md` |
| `lanepower.kicad_sch` | Isolated converter and backup battery. Not fitted on the small vehicle | `docs/hardware/k26-carrier-interfaces.md` |

Still to draw: the power board (safety gate, arming switch, emergency stop, 8 motor channels). The battery sheet moves there.
Parts with a red cross in the drawing have pads but are not fitted on the small vehicle.

The sheets are generated, so change `gen_schematic.py` rather than the drawings:

```
python3 gen_schematic.py .
kicad-cli sch export netlist -o /tmp/n.net k26-carrier.kicad_sch
python3 check_schematic.py /tmp/n.net
```

PL pins are read from `docs/hardware/k26-custom-carrier-io-table.md`, so the schematic follows the pin plan.

`check_schematic.py` compares key IC pins with the datasheet pinouts and the K26 connector with the pin table, looks for
single-pin nets and I2C address clashes, and recalculates the protection thresholds and the 3.3 V window. It does not
replace KiCad's ERC, which has not been run.

## Third-party data

`som240_pins.csv` and the footprints in `carrier.pretty/` are derived from Antmicro's `kria-k26-devboard`
(commit 9ead4df, Apache-2.0, see `carrier.pretty/LICENSE-Apache-2.0.txt`). Changes: two signals renamed to their K26
names (HDA04, HDA09), the level shifter footprint renamed, and the 3D model links removed.
