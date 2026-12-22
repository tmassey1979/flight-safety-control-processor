# ADR 0009: Carrier Motor Drive, Power Stage and Flight-Processor Placement

- **Status:** Accepted (owner decisions, 2026-12-21); power-stage design point confirmed for the subscale vehicle 2026-12-22
- **Relates to:** ADR 0006 (custom carrier), ADR 0007 (onboard ESCs), ADR 0010 (FPGA flies the vehicle; supersedes ADR 0008), FSCP-S-005, S-008, S-009, S-010, S-011, F-011, F-014
- **Revised:** 2026-12-21, decisions 2 to 4 aligned with ADR 0010; sensor and obstacle-pod picks added as decision 9
- **Scope:** the custom K26 carrier's motor drive, power management and the command source for motor outputs
- **Detail:** [`docs/hardware/k26-carrier-architecture.md`](../hardware/k26-carrier-architecture.md)

## Context

The owner wants the carrier to drive the motors itself ("heavy duty MOSFETs"), with all IMUs and sensors
and the power management onboard, for up to 8 motors in quad, hex, octo and coaxial X8 layouts. ADR 0007
allows onboard ESCs behind the output-authority boundary; ADR 0010 (owner choice, superseding ADR 0008's ArduPilot) puts all flight control in the PL.

## Decision

1. **Onboard motor drive.** Each of the 8 channels is a full 3-phase inverter on the carrier: per-motor
   ESC MCU (AM32-class firmware, DShot input), 3-phase gate driver, MOSFET bridge, current and
   temperature sense. Channels are populated per airframe as two 4-channel blocks: 4 motors = block A, 6 = block A + channels 5-6, 8 = both blocks (owner: support 4, 6 or 8 motors, 2026-12-22); layout is configuration, not hardware.
2. **Flight processor is the PL** (ADR 0010). Estimation, stabilization, mixing and obstacle avoidance
   run in the FPGA fabric with no Linux dependency. No separate flight MCU on the carrier. *(Revised: was
   ArduPilot on the A53 cores per ADR 0008.)*
3. **No ESP32 fallback header.** *(Revised: was an ESP32-DevKit1 running ArduPilot.)* If an ESP32 is ever
   added, it is only a minimal backup for FPGA loss (residual hazard under FSCP-S-011) and still goes
   through the arming and emergency-cut path.
4. **Hardware safe-state gate (S-008).** The PL ESC command pins pass through an output-enable buffer with
   pull-downs. Its enable is a hardware AND of `PWRGD_PL` (DONE is not on the SOM connectors), a refresh monitor fed by the PL
   flight controller every control cycle, and the arming loop. Disabled means no DShot frames, so motors
   stay off. In flight, A53/Linux faults, stale command sources and latched FSCP faults are handled by the
   PL controller and do **not** cut the motors; the gate drops outputs only when disarmed, on the bench,
   or when the FPGA itself is lost. *(Revised: `sup_fault_n` removed from the gate.)*
5. **Arming and emergency cut (S-009).** ESC battery power goes through a high-side MOSFET switch with
   precharge. Its enable is a hardwired series loop (arming plug or key, emergency-stop input, bench-mode
   jumper). No FPGA, processor or software signal can close it; the K26 only reads its state.
6. **Power management onboard.** Input protection (eFuse with reverse-blocking FET, TVS), digital rail monitors on a
   PS-side I2C, 5 V main for the SOM, 3.3 V VCCO for HD banks 43 to 45 sequenced after SOM power-good,
   separate low-noise 3.3 V rails for sensor channels A and B, and ESC-side logic powered from the
   switched ESC bus.
7. **Power-stage design point (confirmed by sizing, 2026-12-22, for the subscale vehicle):** 6S LiPo, 40 A continuous / 60 A burst per motor,
   60 V MOSFETs (<= 2 mOhm, 5x6 mm PQFN class), two in parallel per switch (96 total). Part numbers in the
   architecture doc are candidates until stock and thermal checks are done.
8. **Ethernet and microSD** (owner decision, 2026-12-21): one gigabit port and one microSD slot on PS MIO, for
   loading software and storing logs. They are not on the FPGA safety pins. No USB for now.
9. **Sensors and obstacle pods** (picked at the owner's request, 2026-12-21): every flight sensor is wired
   to PL pins. Parts and pins are in `docs/hardware/k26-carrier-sensors.md`; six radar + ToF obstacle pods
   (TI IWR6843AOP + ST VL53L8CX) on two CAN-FD buses are in `docs/hardware/k26-carrier-obstacle-sensing.md`.
   New flight-sensor pins use HP banks 64 (channel A) and 65 (channel B) at VCCO = 1.8 V, because the
   3.3 V HD banks are full. The owner approved the pod plan on condition that one IWR6843AOP evaluation
   board is bench-tested on small obstacles before six pods are built.

10. **Crewed redesign (owner decision, 2026-12-21, ADR 0012):** the onboard motor drive (decisions 1 and 7)
    applies only to the 8-motor subscale uncrewed vehicle. The carrier splits into a **lane board** (SOM,
    sensors, logic power, links) and a stacked **subscale power board** (the 8 inverters and arming switch).
    The crewed vehicle uses three lane boards with external ESCs behind voters. Lane board details:
    `docs/hardware/k26-lane-board.md`.

11. **Cost-down for the first vehicle (owner decision, 2026-12-22):** two ready-made MicoAir 55A 4-in-1
    AM32 ESCs replace the onboard inverters (decisions 1 and 7 become a future option). The stacked board
    becomes a power distribution and arming board (per-block high-side switch with precharge, same S-009
    loop). The lane-board gate becomes an OE-controlled bidirectional bus switch so bidirectional DShot
    replies reach the PL; it still defaults to blocked. Radar pods and the handheld ground station are
    deferred until after the first flights; their connectors stay.

## Consequences

- Full load is about 320 A on the battery bus: busbars or heavy copper, more than one battery connector,
  forced airflow. The stacked split (lane board over a subscale power board) is now decided (decision 10).
- An onboard magnetometer will be disturbed by motor currents; the carrier keeps a footprint for an
  off-board magnetometer.
- The pin plan gains a reviewed "output authority" group (8 ESC command pins plus refresh and enable
  request) once the ESC interface is reviewed; the generator rejects them until then (ADR 0007).
- The pin plan also gains an HP-bank flight-sensor group (IMU C, optical flow, battery monitor, two
  obstacle CAN-FD buses, pod power enables) and a 1.8 V VCCO rail for banks 64/65.
- The obstacle pods add about 12 W on the 5 V rail and need their own firmware on the radar's R4F.
- Motor outputs remain bench-only (S-010) until hazard analysis approves otherwise.

## Revisit when

Battery cell count or per-motor current is confirmed, the board split is decided, or the schematic
(Flux.ai or KiCad) shows the parts do not fit.
