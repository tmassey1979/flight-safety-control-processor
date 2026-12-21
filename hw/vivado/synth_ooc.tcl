# Out-of-context synthesis of fscp_core for the Kria K26 (XCK26, -2LV).
#
# NOT YET RUN: Vivado is not available in this repository's CI. Pin the
# Vivado version (roadmap Phase 0) before treating any result as evidence,
# and record utilization/timing reports with the toolchain version
# (FSCP-RT-005, FSCP-E-002, FSCP-PROT-002).
#
# Usage (from repo root):  vivado -mode batch -source hw/vivado/synth_ooc.tcl
# Override the part (e.g. industrial SOM) with: -tclargs <part>; confirm the
# exact part string against the purchased SOM ordering code first.

set part [expr {[llength $argv] > 0 ? [lindex $argv 0] : "xck26-sfvc784-2LV-c"}]
set out  build/hw/vivado_ooc
file mkdir $out

read_verilog -sv [list \
  hw/rtl/fscp_pkg.sv \
  hw/rtl/fscp_bounded_fifo.sv \
  hw/rtl/fscp_sample_validator.sv \
  hw/rtl/fscp_snapshot_assembler.sv \
  hw/rtl/fscp_command_governor.sv \
  hw/rtl/fscp_mock_output_boundary.sv \
  hw/rtl/fscp_supervisor.sv \
  hw/rtl/fscp_reset_sync.sv \
  hw/rtl/fscp_axil_regs.sv \
  hw/rtl/fscp_core.sv ]
read_xdc -mode out_of_context hw/constraints/fscp_core_ooc.xdc

synth_design -top fscp_core -part $part -mode out_of_context
report_utilization    -file $out/utilization.rpt
report_timing_summary -file $out/timing_summary.rpt
puts "Reports written to $out (part $part, [version -short])"
