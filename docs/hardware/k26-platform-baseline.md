# AMD Kria K26 — FSCP Hardware Baseline

**Status:** K26 compute platform selected; **custom carrier** chosen (2026-12-21); exact SOM variant (commercial/industrial) TBD.  
**Purpose:** Capture vendor facts and architecture implications without assuming the complete carrier design.

## Vendor-documented processing system

AMD K26 DS987 describes:
- Quad Arm Cortex-A53 application processor complex, maximum frequency stated as 1333 MHz in the datasheet.
- Dual Arm Cortex-R5F real-time processor complex, maximum frequency stated as 533 MHz in the datasheet; standalone and lockstep modes are supported.
- Platform Management Unit.
- DDR4 memory controller with configurable QoS.
- System monitor ADC with threshold checks for power and temperature monitoring.
- RTC support, subject to carrier implementation.

AMD's K26 product material lists the programmable logic at approximately 256K system logic cells and 1,248 DSP slices. Exact resources and speed/temperature grade must be confirmed for the purchased SOM ordering code and current DS987 revision.

The K26 SOM uses 4 GB 64-bit DDR4 in documented configurations; the published K26 memory is non-ECC. Confirm exact BOM/ordering code before relying on capacity or memory behavior.

## Architecture implications

1. The FPGA fabric is the proposed parallel data-path engine, not automatically a safety-certified subsystem.
2. R5F is the real-time supervisory processor candidate. Whether it runs standalone or lockstep is an explicit architecture tradeoff; lockstep is not independent computer redundancy.
3. A53/Linux remains outside the critical local control dependency.
4. On-chip BRAM/UltraRAM/distributed memory should be evaluated for bounded-latency data exchange, but memory capacity, port contention, and implementation timing must be measured.
5. DDR QoS does not remove the need to bound traffic, analyze interference, and verify worst-case access latency.
6. The non-ECC DDR fact must appear in the memory fault analysis; do not silently assume ECC.
7. Thermal, power, reset, and clock integrity are board-level design concerns and depend on the chosen carrier and cooling solution.

## Carrier board selection

K26 SOM is not the same thing as a complete development carrier. Candidate K26 starter kits include:
- **KR260 Robotics Starter Kit:** K26-based carrier oriented to robotics, with multiple Ethernet and expansion interfaces.
- **KV260 Vision AI Starter Kit:** K26-based vision carrier, with camera/vision-oriented interfaces.
- **Custom carrier:** permits purpose-designed connectors, power domains, sensor interfaces, and isolation, but increases PCB and bring-up effort.

**Decision (2026-12-21): custom carrier.** The proposed PL pin assignment is in [k26-custom-carrier-io-plan.md](k26-custom-carrier-io-plan.md). Power architecture, connectors, and electrical/isolation design remain carrier-design work under AMD UG1091.

## Sources

- AMD K26 SOM Data Sheet DS987 (current document): https://docs.amd.com/r/en-US/ds987-k26-som
- AMD K26 product page: https://www.amd.com/en/products/system-on-modules/kria/k26.html
- AMD Kria Starter Kit comparison: https://docs.amd.com/api/khub/documents/lwwUFdfst1gWnYUxm9b4PA/content
- AMD Zynq UltraScale+ MPSoC Software Developer Guide UG1137: https://docs.amd.com/r/en-US/ug1137-zynq-ultrascale-mpsoc-swdev

Always re-check the applicable revision and the exact product ordering code before hardware design.
