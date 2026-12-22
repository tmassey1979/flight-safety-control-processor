# FSCP FPGA RTL (K26 prototype)

SystemVerilog RTL for the FPGA-fabric part of the FSCP architecture
([ADR 0001](../docs/decisions/0001-fpga-first-architecture.md),
[ADR 0005](../docs/decisions/ADR-0005-rtl-language-and-verification.md)).

> **Safety boundary:** research/prototype RTL only. It has no physical
> outputs, implements no flight-control laws or actuator protocols, and no
> simulation result here is flightworthiness or certification evidence
> (FSCP-S-005, FSCP-S-006).

## Blocks

| File | Purpose | Reference model |
|---|---|---|
| `rtl/fscp_pkg.sv` | Shared types and encodings. Reset/zero encodings fail closed. | `src/fscp/contracts.py`, `sensor_fabric.py` |
| `rtl/fscp_bounded_fifo.sv` | Bounded per-source queue, latched and counted overflow, high watermark | `queued_ingress.py` |
| `rtl/fscp_sample_validator.sv` | Integrity, future-timestamp, duplicate, out-of-order, regression checks; gap counting | `SensorFabric.ingest` |
| `rtl/fscp_snapshot_assembler.sv` | Per-source validity/freshness, skew, overall validity, overflow degradation | `SensorFabric.snapshot`, `BoundedSensorIngress.snapshot` |
| `rtl/fscp_command_governor.sv` | Fail-closed accept/constrain/reject/degraded decision with reason code and state reference | `governor.py` |
| `rtl/fscp_mock_output_boundary.sv` | Record-only sink; rejects unauthorized, malformed, stale, not-permitted; bounded buffer | `mock_boundary.py` (extended for F-006) |
| `rtl/fscp_supervisor.sv` | Windowed heartbeat and per-request deadline monitor with sticky fault classes | new (F-005, S-002) |
| `rtl/fscp_reset_sync.sv` | PS `pl_resetn0` to synchronous PL reset | K26 mapping |
| `rtl/fscp_axil_regs.sv` | AXI4-Lite slave front end for R5F/A53 access | K26 mapping |
| `rtl/fscp_core.sv` | Integration top; register map in the file header | — |

## Run the checks

Needs Verilator 5.x and Python 3.11+:

```bash
./hw/run_sims.sh
```

This lints all RTL with `-Wall`, regenerates golden vectors from the Python
model into `build/hw/`, and runs every self-checking testbench. CI runs the
same script (`.github/workflows/hw-sim.yml`).

| Testbench | What it checks |
|---|---|
| `tb_fscp_bounded_fifo` | Cycle-accurate comparison with a queue model: directed overflow plus 5,000 random cycles |
| `tb_fscp_fabric_golden` | Validator + snapshot vs `sensor_fabric.py`: about 5,000 golden vectors (all sample statuses; VALID/DEGRADED/INVALID snapshots) |
| `tb_fscp_governor_golden` | Governor vs `governor.py`: 5,000 golden vectors plus RTL-only directed cases |
| `tb_fscp_supervisor_boundary` | Heartbeat early/late, deadline met/missed/overlap, every boundary rejection class |
| `tb_fscp_core` | Whole core through AXI and the sample stream port: fail-closed start-up, ingress to boundary flow, stream/AXI collision, forced queue overflow leading to a DEGRADED decision, supervisor loss, no software write path into the boundary |
| `tb_fscp_core_stress` | Randomized stream and AXI traffic (5 seeds × 3,000 operations), with a fault phase at the end. Checks that every request is decided and reaches the boundary, while the safety assertions run |

### Safety assertions

`fscp_core.sv` carries SystemVerilog assertions that run in every simulation (`verilator --assert`) and are excluded from synthesis:

- each request gets exactly one decision, on the next cycle (F-002)
- ACCEPT/CONSTRAIN only with a healthy supervisor, a met deadline and VALID state (S-001, F-009)
- the boundary records only governor ACCEPT/CONSTRAIN decisions, at most one per cycle (SYS-003, F-001)
- without a snapshot, state is MISSING, never VALID (S-001)
- queues never exceed capacity, and overflow latches never clear (RT-003, RT-004)
- a latched heartbeat fault keeps the supervisor unhealthy (S-002)

The assertions were checked against a deliberately broken governor (one that accepts when the supervisor is unhealthy), and the assertion fired.

Vivado synthesis is scripted (`vivado/synth_ooc.tcl`, part
`xck26-sfvc784-2LV-c`, 100 MHz placeholder clock) but **has not been run**.
No utilization or timing claims exist yet.

## Chip emulator (C#)

`src/Fscp.ChipEmulator` is a cycle-accurate C# model of `fscp_core` (same registers, encodings and latencies). `run_sims.sh` checks it against the RTL: `tb_fscp_core_trace` and `Fscp.ChipEmulator.TraceRunner` replay the same random traces (5 seeds, about 30k cycles each), and the outputs of every cycle must match exactly. `dotnet test src/Fscp.ChipEmulator.Tests` runs directed behavior tests, the 5,000 governor golden vectors (when `FSCP_GOVERNOR_VECTORS` is set, as `run_sims.sh` does), and the bench-session tests.

The Control Station app's CHIP tab runs it through `ChipBenchSession`. It is time-scaled to 100 µs per clock so a phone keeps up; only the time base differs from the 10 ns equivalence check. It is an engineering emulator: it drives no outputs and is not flight evidence (FSCP-S-005, FSCP-S-006).

## Requirements traceability

| Requirement | Where | Evidence |
|---|---|---|
| FSCP-SYS-001 | validator, sample_t source/sequence/timestamp | fabric golden |
| FSCP-SYS-002 | snapshot assembler | fabric golden |
| FSCP-SYS-003, F-001, F-009 | core: boundary fed only by governor port; no AXI write path | tb_fscp_core (blind writes) |
| FSCP-SYS-005, F-005 | supervisor | tb_fscp_supervisor_boundary, tb_fscp_core |
| FSCP-SYS-006, RT-004 | bounded FIFOs, bounded record buffer | tb_fscp_bounded_fifo, core assertions |
| FSCP-SYS-009 | intent enters only as request id + policy assessment | design review, tb_fscp_core |
| FSCP-F-002, F-003 | governor decision kind, reason, state sequence | governor golden |
| FSCP-F-004 | validator statuses, per-source validity | fabric golden |
| FSCP-F-006 | mock boundary rejection classes | tb_fscp_supervisor_boundary |
| FSCP-RT-002 | supervisor `worst_job_cycles` | tb_fscp_supervisor_boundary |
| FSCP-RT-003 | overflow/deadline counters and latches | FIFO and supervisor tests |
| FSCP-S-001 | fail-closed encodings and reset values; unhealthy until first heartbeat | all tbs (reset checks) |
| FSCP-S-002, S-004, S-007 | supervisor independence limits documented in `fscp_supervisor.sv` | review |
| FSCP-S-005 | no physical output ports anywhere in `hw/` | review |
| FSCP-PROT-001 | K26-specific pieces isolated (reset sync, AXI, XDC, Tcl) | review |

## Open items

- Custom carrier chosen. The proposed PL pin plan is `docs/hardware/k26-custom-carrier-io-plan.md`, with `constraints/fscp_k26_custom_carrier_io.xdc` generated by `scripts/gen_k26_io_plan.py`. The top-level RTL with those ports (sensor-bus controllers feeding the stream port) is not written yet. SOM grade is still open.
- Vivado version not pinned. Synthesis/timing not yet run.
- All widths, depths, rates and the 100 MHz clock are placeholders. The requirements allocate none.
- The sample stream port (`s_smp_*`) is the PL ingress path. Sensor interface front ends (SPI/UART/etc. decoders) that feed it are future work and depend on the carrier board.
- `FAULT_INJECT` (0x34) is a bench-only hook. It should be compiled out or locked before any build intended for more than bench experiments.
- The supervisor shares clock, reset, power and silicon with what it monitors. It is not an independent supervisor.
