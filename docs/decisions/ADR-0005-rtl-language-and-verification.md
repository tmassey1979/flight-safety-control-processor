# ADR 0005: RTL Language and Verification Approach

- **Status:** Accepted (owner chose SystemVerilog, 2026-12-21)
- **Date:** 2026-12-21
- **Scope:** FPGA fabric RTL under `hw/`

## Context

ADR 0001 places ingress, validation, bounded data movement and monitoring in
the K26 programmable logic. The offline Python model (`src/fscp`) already
defines the expected behavior of those functions and is covered by unit
tests. FSCP-E-001 requires each change to cite requirements, and FSCP-E-002
requires recorded test runs.

## Decision

1. Write the fabric RTL in **SystemVerilog** (synthesizable subset), vendor-neutral
   except for the isolated K26 pieces (reset synchronizer, AXI4-Lite front end,
   XDC, Vivado Tcl).
2. Treat the Python model as the **reference model**. Generate golden vectors
   from it and require the RTL to match them bit-for-bit on encodings.
3. Verify with open-source **Verilator** in CI on every change to `hw/` or
   `src/fscp/`. Vendor synthesis and timing (Vivado) follow once the toolchain
   version is pinned.
4. Fail closed in encodings: the all-zero/reset value of every status means
   invalid / reject / unhealthy, never healthy (FSCP-S-001).
5. Keep every numeric width, depth, rate and clock as a labeled placeholder
   parameter until requirements allocate values.

## Alternatives

- **VHDL-2008:** strong typing and common in aerospace programs. Not chosen
  for this phase because packages, enums and structs map just as directly in
  SystemVerilog and the open-source simulation flow is stronger. Can be revisited.
- **HLS (C++):** faster iteration, but obscures cycle-level behavior that
  FSCP-RT-001/002 need to reason about.

## Consequences

- RTL behavior changes must be mirrored in the Python model (or vice versa),
  or the golden-vector tests fail.
- Verilator simulation is not timing or silicon evidence (FSCP-S-006, FSCP-PROT-003).
- A formal-verification pass (e.g. SymbiYosys) for the governor priority chain
  and boundary non-bypass property is a natural next step.
