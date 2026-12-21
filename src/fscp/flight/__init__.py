"""Reference model of the FSCP PL flight controller (ADR 0010).

Floating-point Python reference for the FPGA flight-control blocks: state estimation,
cascaded control, motor mixing for up to 8 motors, obstacle avoidance, and the flight
mode manager, plus a rigid-body vehicle simulator to exercise them. The RTL will be
checked against fixed-point golden vectors generated from this model.

SUBSCALE, UNCREWED PROTOTYPE (ADR 0011, FSCP-S-012): not for any vehicle that carries people.
Simulation only. Example vehicle parameters and gains are illustrative and are not
tuned for, or validated on, any real airframe (FSCP-F-012, FSCP-S-006, FSCP-S-010).
"""
