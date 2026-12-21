# ADR 0009: Carrier Motor Drive, Power Stage and Flight-Processor Placement

- **Status:** Accepted (owner decisions, 2026-12-21); power-stage design point Proposed until confirmed
- **Relates to:** ADR 0006 (custom carrier), ADR 0007 (onboard ESCs), ADR 0008 (ArduPilot), FSCP-S-005, S-008, S-009, S-010, F-011, F-012, F-013
- **Scope:** the custom K26 carrier's motor drive, power management and the command source for motor outputs
- **Detail:** [`docs/hardware/k26-carrier-architecture.md`](../hardware/k26-carrier-architecture.md)

## Context

The owner wants the carrier to drive the motors itself ("heavy duty MOSFETs"), with all IMUs and sensors
and the power management onboard, for up to 8 motors in quad, hex, octo and coaxial X8 layouts. ADR 0007
allows onboard ESCs behind the output-authority boundary; ADR 0008 puts flight control in ArduPilot.

## Decision

1. **Onboard motor drive.** Each of the 8 channels is a full 3-phase inverter on the carrier: per-motor
   ESC MCU (AM32-class firmware, DShot input), 3-phase gate driver, MOSFET bridge, current and
   temperature sense. Channels are populated per airframe; layout is configuration, not hardware.
2. **Flight processor on the built-in ARM cores** (owner decision): ArduPilot on the K26 A53/Linux cores,
   as in ADR 0008. No separate flight MCU on the carrier.
3. **Fallback: external ESP32-DevKit1** on an optional header (UART, SPI, 3.3 V, GND). It may supply
   setpoints only into the same PL setpoint block, behind the same governor, safe-state gate and arming
   loop. ArduPilot's ESP32 port is experimental and targets the classic ESP32 only, so it is not the
   primary route.
4. **Hardware safe-state gate (S-008).** The PL ESC command pins pass through an output-enable buffer with
   pull-downs. Its enable is a hardware AND of FPGA configured, `sup_fault_n` high, a refresh monitor fed
   by the boundary, and the arming loop. Disabled means no DShot frames, so motors stay off.
5. **Arming and emergency cut (S-009).** ESC battery power goes through a high-side MOSFET switch with
   precharge. Its enable is a hardwired series loop (arming plug or key, emergency-stop input, bench-mode
   jumper). No FPGA, processor or software signal can close it; the K26 only reads its state.
6. **Power management onboard.** Input protection (eFuse with reverse-blocking FET, TVS), digital rail monitors on a
   PS-side I2C, 5 V main for the SOM, 3.3 V VCCO for HD banks 43 to 45 sequenced after SOM power-good,
   separate low-noise 3.3 V rails for sensor channels A and B, and ESC-side logic powered from the
   switched ESC bus.
7. **Power-stage design point (Proposed):** up to 6S LiPo, 40 A continuous / 60 A burst per motor,
   60 V MOSFETs (<= 2 mOhm, 5x6 mm PQFN class), two in parallel per switch (96 total). Part numbers in the
   architecture doc are candidates until stock and thermal checks are done.
8. **Ethernet and microSD** (owner decision, 2026-12-21): one gigabit port and one microSD slot on PS MIO, for
   loading software and storing logs. They are not on the FPGA safety pins. No USB for now.

## Consequences

- Full load is about 320 A on the battery bus: busbars or heavy copper, more than one battery connector,
  forced airflow. A stacked split (logic board with SOM and sensors over a power board with the 8
  inverters and arming switch) is recommended and still open.
- An onboard magnetometer will be disturbed by motor currents; the carrier keeps a footprint for an
  off-board magnetometer.
- The pin plan gains a reviewed "output authority" group (8 ESC command pins plus refresh and enable
  request) once the ESC interface is reviewed; the generator rejects them until then (ADR 0007).
- Motor outputs remain bench-only (S-010) until hazard analysis approves otherwise.

## Revisit when

Battery cell count or per-motor current is confirmed, the board split is decided, or the schematic
(Flux.ai or KiCad) shows the parts do not fit.
