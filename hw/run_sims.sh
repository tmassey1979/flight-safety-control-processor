#!/usr/bin/env bash
# Lint all FSCP RTL and run every self-checking testbench with Verilator.
# Regenerates golden vectors from the Python reference model first.
# Usage: hw/run_sims.sh   (from the repository root or hw/)
set -euo pipefail
cd "$(dirname "$0")/.."
BUILD="${FSCP_HW_BUILD:-build/hw}"
mkdir -p "$BUILD"
RTL=(hw/rtl/fscp_pkg.sv hw/rtl/fscp_bounded_fifo.sv hw/rtl/fscp_sample_validator.sv
     hw/rtl/fscp_snapshot_assembler.sv hw/rtl/fscp_command_governor.sv
     hw/rtl/fscp_mock_output_boundary.sv hw/rtl/fscp_supervisor.sv
     hw/rtl/fscp_reset_sync.sv hw/rtl/fscp_axil_regs.sv hw/rtl/fscp_core.sv)

verilator --version
echo "== lint (fscp_core, -Wall)"
verilator --lint-only -Wall -Wno-UNUSEDPARAM "${RTL[@]}" --top-module fscp_core

echo "== flight mixer (lint, table freshness)"
FLIGHT_RTL=(hw/rtl/fscp_flight_pkg.sv hw/rtl/fscp_mixer.sv)
verilator --lint-only -Wall -Ihw/rtl "${FLIGHT_RTL[@]}" --top-module fscp_mixer
python3 -I hw/scripts/gen_mixer_tables.py "$BUILD/fscp_mixer_tables.svh"
cmp "$BUILD/fscp_mixer_tables.svh" hw/rtl/fscp_mixer_tables.svh || { echo "fscp_mixer_tables.svh is stale: regenerate it"; exit 1; }

echo "== golden vectors"
python3 -I hw/scripts/gen_fabric_vectors.py "$BUILD/fabric_golden.txt"
python3 -I hw/scripts/gen_governor_vectors.py "$BUILD/governor_golden.txt"
python3 -I hw/scripts/gen_mixer_vectors.py "$BUILD/mixer_golden.txt"

run_tb() {
  local top="$1"; shift
  echo "== $top"
  verilator --binary --timing --assert -Wno-TIMESCALEMOD -Wno-fatal -Wno-WIDTH -Wno-UNUSED -Wno-PINCONNECTEMPTY \
    "${RTL[@]}" "hw/tb/$top.sv" --top-module "$top" -Mdir "$BUILD/obj_$top" >/dev/null
  "$BUILD/obj_$top/V$top" "$@"
}

run_tb tb_fscp_bounded_fifo
run_tb tb_fscp_fabric_golden +VECTORS="$BUILD/fabric_golden.txt"
run_tb tb_fscp_governor_golden +VECTORS="$BUILD/governor_golden.txt"
run_tb tb_fscp_supervisor_boundary
run_tb tb_fscp_core
run_tb tb_fscp_core_stress +SEED=1 +OPS=3000
for seed in 2 3 4 5; do
  "$BUILD/obj_tb_fscp_core_stress/Vtb_fscp_core_stress" +SEED=$seed +OPS=3000
done
echo "== tb_fscp_mixer_golden"
verilator --binary --timing --assert -Wno-TIMESCALEMOD -Wno-fatal -Wno-WIDTH -Wno-UNUSED -Ihw/rtl \
  "${FLIGHT_RTL[@]}" hw/tb/tb_fscp_mixer_golden.sv --top-module tb_fscp_mixer_golden -Mdir "$BUILD/obj_tb_fscp_mixer_golden" >/dev/null
"$BUILD/obj_tb_fscp_mixer_golden/Vtb_fscp_mixer_golden" +VECTORS="$BUILD/mixer_golden.txt"

# ---- C# chip emulator vs RTL: identical random traces, every cycle compared ----
echo "== chip emulator equivalence (src/Fscp.ChipEmulator vs fscp_core RTL)"
command -v dotnet >/dev/null || { echo "dotnet SDK not found: needed for the chip emulator check"; exit 1; }
dotnet build src/Fscp.ChipEmulator.TraceRunner -c Release -v q -nologo >/dev/null
run_tb tb_fscp_core_trace +TRACE=/dev/null +OUT=/dev/null >/dev/null
for seed in 1 2 3 4 5; do
  python3 -I hw/scripts/gen_core_trace.py "$BUILD/trace$seed.txt" --seed "$seed" --cycles 30000 >/dev/null
  "$BUILD/obj_tb_fscp_core_trace/Vtb_fscp_core_trace" +TRACE="$BUILD/trace$seed.txt" +OUT="$BUILD/trace$seed.rtl" >/dev/null
  dotnet src/Fscp.ChipEmulator.TraceRunner/bin/Release/net10.0/Fscp.ChipEmulator.TraceRunner.dll \
    "$BUILD/trace$seed.txt" "$BUILD/trace$seed.emu" >/dev/null
  if ! cmp -s "$BUILD/trace$seed.rtl" "$BUILD/trace$seed.emu" || [ ! -s "$BUILD/trace$seed.rtl" ]; then
    echo "FAIL emulator/RTL mismatch, seed $seed:"; diff "$BUILD/trace$seed.rtl" "$BUILD/trace$seed.emu" | head -20; exit 1
  fi
  echo "PASS emulator matches RTL on every cycle (seed $seed, $(wc -l < "$BUILD/trace$seed.rtl") cycles)"
done
FSCP_GOVERNOR_VECTORS="$PWD/$BUILD/governor_golden.txt" dotnet test src/Fscp.ChipEmulator.Tests -v q -nologo

echo "== all hardware testbenches passed"
