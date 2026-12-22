# K26 carrier: motor gate, arming, radio kill and power distribution board

Status: draft schematic, 2026-12-22. Sheets `motors` and `radio` in `hw/carrier/`, plus a separate board in `hw/carrier/power-board/`.
Not reviewed or built. The arming logic was stepped in a logic model only (`sim_arming.py`). KiCad ERC reports no errors, see `hw/carrier/README.md`. No analog simulation.
Supports ADR 0007, ADR 0009 decision 11, FSCP-S-008, S-009 and S-010. Motors are driven by two ready-made MicoAir 55A 4-in-1 AM32 controllers.

## Two independent ways to stop the motors

1. **Signal gate** (carrier): a two-way bus switch, SN74CB3Q3245PWR, passes the eight motor signals and the speed replies. It is open only while
   `esc_refresh` toggles, `PWRGD_PL` is high and the arming loop is closed. The refresh detector expires 5 ms after the last rising edge.
2. **Power switches** (power board): one MOSFET switch per controller, on only while the arming loop is closed.

Everything defaults to off: pull-downs on the motor signals and enable lines, a pull-up on the gate's blocking input.

## Arming

- The arming plug and the stop switch each have two contacts. One reports the loop. The other carries the enable itself, so opening
  either one removes the enable even if the carrier's logic has failed.
- Arming needs plug and stop closed **and** valid not-kill pulses from **both** radio receivers.
- A radio kill latches. Releasing it does not restart the motors. Open and close the plug or the stop switch to arm again.
- Losing one or both radio signals in flight does not cut the motors.
- R423 (not fitted) replaces R422 for bench work with only the first receiver. Propellers off.

| FPGA input | Meaning |
|---|---|
| `disc_in[0]` | 1 = armed |
| `disc_in[1]` | 1 = plug and stop switch closed |
| `disc_in[2]` | 1 = radio kill latched |
| `disc_in[3]`, `disc_in[4]` | 1 = receiver 1, receiver 2 healthy and not-kill |

The controllers get power about 0.35 s after `disc_in[0]` rises. The FPGA should hold the motor signals low until they have started.

## Radio kill decoder, one per receiver

| Rule | Nominal | With 12% timing tolerance |
|---|---|---|
| Kill: 4 pulses in a row longer than | 1.73 ms | 1.52 to 1.94 ms |
| Not-kill: 4 pulses in a row shorter than | 1.24 ms | 1.09 to 1.38 ms |
| Signal lost after | 0.1 s without a pulse | |

At 50 Hz a kill acts within about 0.1 s. There is no lower limit on pulse length, so electrical noise at about 10 Hz or faster could look like a healthy
not-kill signal before arming. It cannot look like a kill. The receivers must send 2.0 ms for kill and 1.0 ms for not-kill,
at 50 Hz, with "No Pulses" on signal loss. The 12% is an estimate, so measure both thresholds at the test points before the first flight.

J67 is the ER4: 5 V, ground, pulse. J68 is the 915 MHz backup: 5 V, ground, CRSF (`rc2_rx`), pulse. Each has its own resettable fuse.

## Motor controller connectors

J65 goes to controller A, J66 to controller B. JST SH 8-pin: 1 current, 2 telemetry, 3 to 6 motor signals 4 to 1, 7 battery voltage (left open), 8 ground.

| Aircraft | Controller A (J65, `esc_cmd` 0 to 3) | Controller B (J66, `esc_cmd` 4 to 7) | Bar J212 to J213 |
|---|---|---|---|
| 6 motors, 6 arms (first build, Terry, 2026-12-22) | Three motors | Three motors | Fitted: either pack feeds all six |
| 8 motors, stacked | M0 to M3, top | M4 to M7, bottom | Not fitted: one pack per side |
| 4 motors | Four motors | Not used | Not needed with one pack on input 1 |

For 6 motors, which three go on each controller is still open. The bar covers a lost pack, not a lost motor controller, which stops three motors.

The order comes from a [published manual](https://docs.robofusion.net/esc/am32-4in1-esc-user-manual) that marks pin 2 as unused, so the telemetry resistors
R435 and R436 are not fitted. **Check the real board and cable end to end before plugging in**, because that cable carries battery voltage on one pin.

Current outputs (12.75 mV per amp) go to an ADS1115 at 0x4A on the housekeeping bus. 220 A reads 2.8 V.

## Video

9 V, 1 A buck (LM5164DDAT) from the battery with its own fuse, so a video short cannot trip the computer supply. Off until Linux raises
MIO40. Serial data is UART0, MIO38 receive and MIO39 transmit, shifted from 1.8 V to 3.3 V. J69: 9 V, ground, transmit, receive.

## Power distribution board

| Block | As drawn |
|---|---|
| Battery inputs | Two XT90-S pigtails bolted to M5 pads. The board-mounted XT90 is rated only 45 A by [Amass](https://www.china-amass.net/uploads/XT90PW-M-SPEC.pdf). Grounds are common. A copper bar across J212 and J213 joins the two buses after the ideal diodes |
| Pack ideal diodes | One LM74700QDBVRQ1 and three IPT010N08NM5 per pack. Current can only leave a pack, so a shorted or lower pack does not drain the good one. The controller reacts to about 11 mV of reverse voltage in 0.75 us at most ([data sheet](https://ti.com/lit/pdf/SNOSD17)). SMCJ26CA on the pack side limits the voltage spike |
| Monitor | One INA228 per pack, 0x40 for pack 1 and 0x44 for pack 2, each across its own 0.2 mohm shunt. **The FPGA must read both and use 0.2 mohm, was 0.1.** 100 A reads 20 mV and 2 W of the 10 W rating, full scale 205 A |
| Switches | TPS48111LQDGXRQ1 with four IPT010N08NM5 per block, for 100 A per side (coaxial X8, estimate from the sizing work). About 1 W per MOSFET at 100 A, estimated hot. Two would have run at about 4 W each |
| Protection | Trips only on a short: about 250 A (219 to 282 A). Retries after about 1.5 s. A lower limit could cut motors in flight |
| Undervoltage | Off below 7.5 V, far under any usable pack voltage |
| Precharge | 25 ohm for 0.35 s, enough for about 3,000 uF per controller |
| Carrier feed | Each pack feeds it through its own 15 A fuse and ideal diode (LM74700 and CSD18563Q5A). The two join at one XT30, so that connector and its cable are still shared. It runs while the motors are off and after the loss of either pack. This small current is taken ahead of the pack shunts, so the monitors do not count it |
| Bench tests | Connect a current-limited supply in place of a pack |

## Size estimate for pricing

From part outlines, not from a layout: carrier about 130 x 115 mm, 8 layers, parts on both sides. About half of its part area is pads
for the larger vehicle that stay empty. Without them it would be about 100 x 90 mm. Power board about 120 x 90 mm, 4 layers of 2 oz copper. 4 oz outer
copper is not suitable because the switch driver has 0.5 mm pin spacing.

## Limits at 100 A per side

- Layout rule: battery and output paths at least 30 mm wide, with at least two of the four 2 oz layers each for supply and return. That loses roughly 1.6 W per 40 mm of
  path at 100 A. Use solder-filled or bar-reinforced copper where it gets narrower.
- Lugs and 8 AWG wire on every M5 pad. No thinner wire.
- **6 motors, estimates:** about 150 A at full throttle, so 75 A per pack and per controller. With one pack left, the FPGA caps the total at 110 A, inside the
  120 A pack rating. The ideal diode MOSFETs then run at about 2.1 W each, or 1 W at 75 A.
- Packs at different voltages are safe to connect, but the higher one carries all the current until they match. The FPGA should compare the two INA228 voltages
  and refuse to arm when they differ too much. The board has no hardware block for this.
- 8 motors without the bar: about 100 A per pack. If one drops out, its four motors stop and the other pack stays at about 100 A.
- Check the XT90-S connector rating and temperature on the bench.
- The trip point stays at about 250 A (219 at the lowest), at least twice the full-throttle current.
- Not simulated: no thermal model or bench measurement yet.

## Open

- TPS48111, shunts, video inductor and fuses have no footprint yet.
- Surge clamp behaviour when a switch opens at high current is not simulated. The same goes for an ideal diode opening into a shorted pack. Bench test that
  with a current-limited supply before relying on it.
- Receiver pulse voltage is not stated by RadioMaster. The input accepts 3.3 V and, through 10 kohm, tolerates 5 V.
- The 9 V supply is limited to about 1 A. Confirm the Ascent Lite's real current.
