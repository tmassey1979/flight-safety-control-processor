# K26 carrier: radar and obstacle sensing

Status: approved by Terry 2026-12-21 (evaluation-board test first, see below). Started after Terry asked that the FPGA keep the vehicle stable and avoid obstacles seen by radar and the other sensors. Terry then chose "FPGA flies everything" (ADR-0010, FSCP-F-014): the PL does estimation, stabilization, mixing and obstacle avoidance. Parts are subject to stock check.

## What the FPGA needs

- Read every obstacle sensor **directly from the PL**, with no Linux in the path.
- 360 degree horizontal coverage plus down (and optionally up).
- Keep A/B channel separation like the other sensors.
- Survive cable runs from the arms or frame edges to the carrier, because forward/side-looking sensors can't see through the carrier or the frame.

## Design: identical "obstacle pods" on two CAN-FD buses

Each pod is a small satellite board:

| Part on each pod | Role | Notes |
|---|---|---|
| TI **IWR6843AOP** 60-64 GHz radar, antenna on package | Obstacle range, angle and velocity (point cloud), works in dust, smoke, dark and glare | 3 TX / 4 RX, integrated Cortex-R4F + C674x DSP, I/O at 1.8 V or 3.3 V, CAN-FD built in, ACTIVE at TI |
| ST **VL53L8CX** 8x8 multizone time-of-flight | Near-field (up to about 4 m) obstacle grid, catches thin or low-reflectivity things radar can miss | Read by the radar's R4F over SPI/I2C on the pod |
| TI LP87524-class PMIC + QSPI flash + 40 MHz crystal | Radar power and boot | TI reference pattern for xWR6843 |
| TCAN1044AV-class CAN-FD transceiver | Link to carrier | |

The radar's R4F runs our pod firmware (TI mmWave SDK): it processes the radar frame, reads the ToF grid, and sends one timestamped obstacle frame per cycle on CAN-FD. Radars take turns on a schedule broadcast by the FPGA, so they don't interfere with each other.

### Pod placement and channel split

| Pod | Direction | Bus | Populate |
|---|---|---|---|
| P1 | Forward | OBST-A | always |
| P2 | Left | OBST-A | always |
| P3 | Down (can sit directly on the carrier underside) | OBST-A | always |
| P4 | Rear | OBST-B | always |
| P5 | Right | OBST-B | always |
| P6 | Up | OBST-B | optional |

Each channel alone covers forward/left/down or rear/right/up, so one bus failure leaves half the coverage instead of none. Radar azimuth field of view per pod is wide (AOP antennas, about 120 degrees class; confirm from the data sheet), so 4 horizontal pods give 360 degrees with overlap.

### Data rate check

About 50 points x 12 bytes + ToF grid per pod frame, 20 Hz, 3 pods per bus: well under 0.5 Mbit/s against a 5 Mbit/s CAN-FD data phase.

## Carrier and pin plan changes

**PL pins (new OBST group)**: 5 per channel on HP banks 64 (A) and 65 (B) at VCCO = 1.8 V: `obst_can_{a,b}_tx/rx/stby`, `obst_{a,b}_pwr_en` and `obst_{a,b}_chain_en`. The full new-pin list, with the other flight sensors that moved to the PL, is in [k26-carrier-sensors.md](k26-carrier-sensors.md#new-pl-pins-for-the-fpga-threads-pin-plan). SOM240 pin numbers come from the FPGA thread's regenerated pin table.

**Bus topology: daisy chain, not star.** Three separate cables per bus would form a star and reflect at CAN-FD speeds. Each pod has two connectors (in and out) and the bus runs carrier -> pod -> pod -> pod. The carrier terminates its end with 120 ohm; the last pod on each chain closes the bus with a jumper-selectable 120 ohm. Data phase is set to **2 Mbit/s** (load is under 0.5 Mbit/s), which leaves margin on long cables. The carrier switches one 5 V feed per chain.

**Carrier hardware:** 2 CAN-FD transceivers (TCAN1044AV class, VIO 1.8 V), 2 chain connectors (one per bus), current-limited 5 V feeds (TPS259531), 120 ohm termination at the carrier end of each bus.

**Pod connectors:** two JST XA 6-pin locking per pod (in/out, same pinout): 1 = +5 V, 2 = CAN-H, 3 = CAN-L, 4 = GND, 5 = GND, 6 = chain enable, passed on by each pod. Supply 5 V; budget **1 A peak, 0.4 A average per pod** (radar chirp bursts plus PMIC losses; confirm with TI's mmWave power calculator).

**Sensor figures for the FPGA thread:** radar frame rate 10 to 30 Hz (configurable), ToF 8x8 at up to 15 Hz; radar field of view about 120 x 120 degrees per AOP pod (confirm from the IWR6843AOP data sheet); 6 pods, 3 per bus; one obstacle frame per pod per cycle, about 1 kB.

**Power budget:** an IWR6843AOP pod is on the order of 1 to 2 W while chirping (confirm from TI's power calculator). Budget 2 W x 6 = **12 W on the 5 V rail**, about 2.4 A extra. The 5 V main buck must grow accordingly.

### Carrier side as drawn

Draft, 2026-12-21, `hw/carrier/pods.kicad_sch`, one copy per chain:

- **5 V feed:** the carrier switches one feed per chain with a TPS259531 eFuse, off by default, 2.5 A limit (806 ohm). Its fault output
  joins `PWR_ALERT_N`.
- **Connector: JST XA 6-pin (2.5 mm, locking, 3 A), not JST GH.** The first cable carries all three pods, about 1.2 A average and up to
  3 A, and GH contacts are rated 1 A. The pods need XA on both ends too. Pin order is unchanged.
- **Pin 6, chain enable:** 3.3 V, driven by the FPGA to the first pod only. Each pod starts when its input goes high and raises its output
  to the next pod once it is running. This starts pods one at a time and tells each pod its place in the chain.
- **CAN-FD:** TCAN1044AVDRQ1, in standby until the FPGA drives it, split 120 ohm at the carrier, ESD2CAN24 at the connector.
- A cut cable also cuts off every pod behind it. The FPGA must treat a silent pod as an unknown direction, not a clear one.
- The 2.5 A limit relies on the radars taking turns and the pods starting in sequence. Measure both on the evaluation board.

## Ground station / A53 side

ArduPilot is dropped (ADR-0010), so nothing outside the PL needs the obstacle data to fly. The PL may copy a fused 360 degree distance set to the A53 (status registers) for display and logging in the control station only.

## Decision and next step

- **Terry approved the six-pod plan on 2026-12-21**, on the condition that **one TI IWR6843AOP evaluation board is bought and bench-tested on small obstacles (wires, branches, thin poles) before six pods are built.** Pod board layout waits for that result.

## Still open

- Pod firmware is new work (TI mmWave SDK on the R4F); FPGA thread to define the obstacle frame format.
- Whether to add a forward stereo/depth camera later on bank 66 / MIPI.
- Exact radar range for small obstacles (wires, branches) needs bench measurement.
