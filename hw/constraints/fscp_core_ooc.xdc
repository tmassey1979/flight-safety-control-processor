# Out-of-context timing constraint for fscp_core on the K26 PL.
#
# PLACEHOLDER: 100 MHz is a prototype synthesis target only. The
# requirements allocate no clock rate (FSCP-RT-001, "Not yet allocated").
# In a block-design flow the clock is PS pl_clk0 and is constrained by the
# Zynq UltraScale+ PS IP; this file is for standalone OOC runs.
# Any timing result must record clock, toolchain, and build settings
# (FSCP-RT-005).
create_clock -name pl_clk0 -period 10.000 [get_ports clk]

# pl_resetn0 is asynchronous to the PL clock; fscp_reset_sync handles it.
set_false_path -from [get_ports arst_n]
