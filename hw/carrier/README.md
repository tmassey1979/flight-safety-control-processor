# K26 carrier schematic (KiCad)

Open `k26-carrier.kicad_pro` in KiCad 7 or newer. Status: draft, power sheet only. Not reviewed, simulated or built.

The power sheet is generated, so change `gen_power.py` rather than the drawing:

```
python3 gen_power.py .
kicad-cli sch export netlist -o /tmp/n.net k26-carrier.kicad_sch
python3 check_power.py /tmp/n.net
```

`check_power.py` compares key IC pins with the datasheet pinouts, looks for single-pin nets and I2C address clashes, and
recalculates the protection thresholds and the 3.3 V window. It does not replace KiCad's ERC, which has not been run.
Parts, reasons and open items: `docs/hardware/k26-carrier-power-block.md`.
