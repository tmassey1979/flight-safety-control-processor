// FSCP prototype core for the K26 programmable logic. NON-ACTUATING.
//
// Data path (all inside the fabric):
//
//   AXI sample regs -> per-source bounded FIFOs -> round-robin drain ->
//   sample validator -> snapshot assembler --(state)--> command governor
//   AXI intent regs ------------------(request id + policy)--^     |
//   supervisor (heartbeat + governor deadline) --(health)----^     v
//                                       mock output boundary (record only)
//
// The ONLY external interface is the AXI4-Lite register port plus clock
// and reset. There is no physical output of any kind (FSCP-S-005).
// Software can write samples, intent requests and configuration, but has
// no write path into the mock output boundary: the boundary's only input
// is the governor decision port, wired with the authorized issuer tag
// (FSCP-SYS-003, FSCP-F-001, FSCP-F-009).
//
// Sensor samples enter through either:
//   * the sample stream port (s_smp_*): the PL ingress path, one sample
//     per cycle, never back-pressured; a full queue is an explicit,
//     latched overflow (FSCP-RT-003), or
//   * AXI sample registers: bench-only emulation of sensor ingress
//     (k26-partition-and-timing-model.md).
// The stream has priority. An AXI push in the same cycle as a stream
// sample is refused and counted in INJECT_COLLISIONS (never silently lost).
//
// Prototype mapping notes (FSCP-PROT-001..003):
//   * clk = PS pl_clk0, arst_n = PS pl_resetn0
//   * now_ns is a free-running counter advanced by NS_PER_CYCLE; it is a
//     prototype timebase, not a validated aircraft time reference
//   * NUM_SRC, FIFO_DEPTH, NS_PER_CYCLE are placeholders, not requirements
//
// Register map (32-bit, byte addresses). W = write, R = read.
//   0x00 R  ID            0x46534350 ("FSCP")
//   0x04 W  CTRL          [0] push sample [1] take snapshot [2] submit intent
//                         [3] heartbeat kick [4] pop decision record
//   0x08 W  SAMPLE_SEQ
//   0x0C W  SAMPLE_TS_LO
//   0x10 W  SAMPLE_TS_HI
//   0x14 W  SAMPLE_META   [3:0] source [15:8] version [16] digest present
//                         [17] integrity ok
//   0x18 W  INTENT        [15:0] request id [23:16] policy reason
//                         [24] permitted [25] constrained
//   0x1C RW MAX_STATE_AGE_NS     0x20 RW MAX_DECISION_AGE_NS
//   0x24 RW MAX_SKEW_NS          0x28 RW HB_MIN_CYCLES
//   0x2C RW HB_MAX_CYCLES        0x30 RW DEADLINE_CYCLES
//   0x34 RW FAULT_INJECT  [0] hold queue drain (bench fault injection; lets
//                         tests force queue overflow). Reset value 0.
//   0x40+4i RW SRC_MAX_AGE_NS[i]
//   0x80 R  NOW_NS_LO (reading latches NOW_NS_HI)   0x84 R NOW_NS_HI
//   0x88 R  STATUS        [1:0] ingress validity [3:2] fabric validity
//                         [4] snapshot taken [5] supervisor healthy
//                         [6] deadline met [11:8] supervisor fault flags
//                         [12] record buffer empty [13] skew present
//                         [23:16] queue overflow latched (per source)
//                         [26:24] last sample status [30:28] last boundary result
//   0x8C R  DECISION      [15:0] request id [17:16] kind [25:18] reason
//   0x90 R  DECISION_STATE_SEQ
//   0x94 R  SAMPLES_REJECTED     0x98 R UNKNOWN_SOURCE_PUSHES
//   0xBC R  INJECT_COLLISIONS
//   0x9C R  BOUNDARY_RECORDED    0xA0 R BOUNDARY_REJECTED
//   0xA4 R  DEADLINE_MISSES      0xA8 R SKEW_NS (low 32 bits)
//   0xAC R  RECORD        [15:0] request id [17:16] kind [25:18] reason
//   0xB0 R  RECORD_STATE_SEQ     0xB4 R WORST_JOB_CYCLES
//   0xB8 R  SNAPSHOT_SEQ
//   0xC0+4i R SRC_STATUS[i] [1:0] validity [4:2] reason [5] overflow latched
//                         [15:8] queue depth [23:16] high watermark
//   0xE0+4i R SRC_SEQ[i]
// Unmapped reads return 0xBAD0_ADD0.
//
// Traceability: FSCP-SYS-001..003, FSCP-SYS-005, FSCP-SYS-006, FSCP-SYS-009,
// FSCP-F-001..006, FSCP-F-009, FSCP-RT-003, FSCP-RT-004, FSCP-S-001,
// FSCP-S-002, FSCP-S-005, FSCP-PROT-001
module fscp_core
  import fscp_pkg::*;
#(
  parameter int NUM_SRC      = 4,   // max 8 for this register map
  parameter int FIFO_DEPTH   = 8,
  parameter int REC_DEPTH    = 16,
  parameter int NS_PER_CYCLE = 10   // 100 MHz placeholder
) (
  input  logic        clk,
  input  logic        arst_n,

  input  logic [7:0]  s_axil_awaddr,
  input  logic        s_axil_awvalid,
  output logic        s_axil_awready,
  input  logic [31:0] s_axil_wdata,
  input  logic [3:0]  s_axil_wstrb,
  input  logic        s_axil_wvalid,
  output logic        s_axil_wready,
  output logic [1:0]  s_axil_bresp,
  output logic        s_axil_bvalid,
  input  logic        s_axil_bready,
  input  logic [7:0]  s_axil_araddr,
  input  logic        s_axil_arvalid,
  output logic        s_axil_arready,
  output logic [31:0] s_axil_rdata,
  output logic [1:0]  s_axil_rresp,
  output logic        s_axil_rvalid,
  input  logic        s_axil_rready,

  // PL sensor-ingress stream (always ready; overflow is explicit)
  input  logic        s_smp_valid,
  input  fscp_pkg::sample_t s_smp_data,
  output logic        s_smp_ready
);

  initial begin
    if (NUM_SRC < 1 || NUM_SRC > 8) $fatal(1, "fscp_core: NUM_SRC must be 1..8");
  end

  localparam logic [3:0] GOVERNOR_TAG = 4'hA;
  localparam int DEP_W = $clog2(FIFO_DEPTH+1);
  localparam int IDX_W = (NUM_SRC > 1) ? $clog2(NUM_SRC) : 1;

  // ---------------------------------------------------------------- reset
  logic rst_n;
  fscp_reset_sync u_rst (.clk, .arst_n, .rst_n);

  // ---------------------------------------------------------------- time
  logic [TS_W-1:0] now_ns;
  always_ff @(posedge clk) begin
    if (!rst_n) now_ns <= '0;
    else        now_ns <= now_ns + TS_W'(NS_PER_CYCLE);
  end

  // ---------------------------------------------------------------- AXI
  logic        reg_wr, reg_rd;
  logic [7:0]  reg_waddr, reg_raddr;
  logic [31:0] reg_wdata, reg_rdata;

  fscp_axil_regs #(.ADDR_W(8)) u_axil (.clk, .rst_n, .*);

  // ---------------------------------------------------------------- config / staging
  logic [SEQ_W-1:0]    smp_seq;
  logic [TS_W-1:0]     smp_ts;
  logic [31:0]         smp_meta, intent;
  logic [31:0]         cfg_max_state_age, cfg_max_dec_age, cfg_max_skew;
  logic [31:0]         cfg_hb_min, cfg_hb_max, cfg_deadline;
  logic                cfg_hold_drain;
  logic [31:0]         cfg_src_age [NUM_SRC];
  logic [TS_W-1:0]     src_age_cfg [NUM_SRC];
  logic [31:0]         now_hi_latch;

  wire ctrl_wr     = reg_wr && reg_waddr == 8'h04;
  wire push_sample = ctrl_wr && reg_wdata[0];
  wire snap_cmd    = ctrl_wr && reg_wdata[1];
  wire submit      = ctrl_wr && reg_wdata[2];
  wire hb_kick     = ctrl_wr && reg_wdata[3];
  wire rec_pop     = ctrl_wr && reg_wdata[4];

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      smp_seq <= '0; smp_ts <= '0; smp_meta <= '0; intent <= '0;
      // Fail-closed defaults: zero ages make everything stale until
      // software configures real limits.
      cfg_max_state_age <= '0; cfg_max_dec_age <= '0; cfg_max_skew <= '0;
      cfg_hb_min <= '0; cfg_hb_max <= '0; cfg_deadline <= 32'd4;
      cfg_hold_drain <= 1'b0;
      for (int i = 0; i < NUM_SRC; i++) cfg_src_age[i] <= '0;
    end else if (reg_wr) begin
      case (reg_waddr)
        8'h08: smp_seq            <= reg_wdata;
        8'h0C: smp_ts[31:0]       <= reg_wdata;
        8'h10: smp_ts[63:32]      <= reg_wdata;
        8'h14: smp_meta           <= reg_wdata;
        8'h18: intent             <= reg_wdata;
        8'h1C: cfg_max_state_age  <= reg_wdata;
        8'h20: cfg_max_dec_age    <= reg_wdata;
        8'h24: cfg_max_skew       <= reg_wdata;
        8'h28: cfg_hb_min         <= reg_wdata;
        8'h2C: cfg_hb_max         <= reg_wdata;
        8'h30: cfg_deadline       <= reg_wdata;
        8'h34: cfg_hold_drain     <= reg_wdata[0];
        default: begin
          for (int i = 0; i < NUM_SRC; i++)
            if (reg_waddr == 8'(32'h40 + 4*i)) cfg_src_age[i] <= reg_wdata;
        end
      endcase
    end
  end

  always_comb for (int i = 0; i < NUM_SRC; i++) src_age_cfg[i] = TS_W'(cfg_src_age[i]);

  sample_t staged_sample;
  assign staged_sample = '{source_id: smp_meta[3:0], seq_num: smp_seq,
                           timestamp_ns: smp_ts, payload_version: smp_meta[15:8],
                           digest_present: smp_meta[16], integrity_ok: smp_meta[17]};

  // ---------------------------------------------------------------- ingress FIFOs
  // Ingress select: stream has priority over AXI injection.
  assign s_smp_ready = 1'b1;
  wire     in_push   = s_smp_valid || push_sample;
  sample_t in_sample;
  assign in_sample = s_smp_valid ? s_smp_data : staged_sample;
  wire inject_collision = s_smp_valid && push_sample;
  logic [CNT_W-1:0] inject_collisions;
  wire push_known = (32'(in_sample.source_id) < NUM_SRC);
  logic [NUM_SRC-1:0] q_empty, q_rd, q_ovf_latched;
  sample_t            q_data [NUM_SRC];
  logic [DEP_W-1:0]   q_depth [NUM_SRC], q_hwm [NUM_SRC];
  logic [CNT_W-1:0]   unknown_pushes;

  for (genvar g = 0; g < NUM_SRC; g++) begin : g_q
    /* verilator lint_off PINCONNECTEMPTY */
    fscp_bounded_fifo #(.WIDTH(SAMPLE_W), .DEPTH(FIFO_DEPTH)) u_fifo (
      .clk, .rst_n,
      .wr_en(in_push && push_known && in_sample.source_id == SRC_W'(g)),
      .wr_data(in_sample), .wr_accepted(), .wr_overflow(),
      .rd_en(q_rd[g]), .rd_data(q_data[g]),
      .empty(q_empty[g]), .full(),
      .depth(q_depth[g]), .high_watermark(q_hwm[g]),
      .accepted_count(), .overflow_count(),
      .overflow_latched(q_ovf_latched[g])
    );
    /* verilator lint_on PINCONNECTEMPTY */
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      unknown_pushes    <= '0;
      inject_collisions <= '0;
    end else begin
      if (in_push && !push_known && !(&unknown_pushes)) unknown_pushes <= unknown_pushes + 1'b1;
      if (inject_collision && !(&inject_collisions)) inject_collisions <= inject_collisions + 1'b1;
    end
  end

  // Round-robin drain: at most one sample per cycle into the validator.
  logic [IDX_W-1:0] rr_ptr, pick;
  logic             pick_valid;
  always_comb begin
    pick = rr_ptr; pick_valid = 1'b0;
    for (int k = 0; k < NUM_SRC; k++) begin
      logic [IDX_W-1:0] idx;
      idx = IDX_W'((32'(rr_ptr) + 32'(k)) % NUM_SRC);
      if (!cfg_hold_drain && !pick_valid && !q_empty[idx]) begin
        pick = idx; pick_valid = 1'b1;
      end
    end
    q_rd = '0;
    if (pick_valid) q_rd[pick] = 1'b1;
  end

  always_ff @(posedge clk) begin
    if (!rst_n) rr_ptr <= '0;
    else if (pick_valid) rr_ptr <= (int'(pick) == NUM_SRC-1) ? '0 : pick + 1'b1;
  end

  // ---------------------------------------------------------------- validator
  logic               v_status_valid;
  sample_status_e     v_status;
  logic [SRC_W-1:0]   v_status_source;
  logic [NUM_SRC-1:0] has_sample, gap_pending;
  logic [SEQ_W-1:0]   latest_seq [NUM_SRC];
  logic [TS_W-1:0]    latest_ts  [NUM_SRC];
  logic [CNT_W-1:0]   missing_count [NUM_SRC];
  logic [CNT_W-1:0]   samples_rejected;
  sample_status_e     last_sample_status;

  fscp_sample_validator #(.NUM_SRC(NUM_SRC)) u_val (
    .clk, .rst_n,
    .in_valid(pick_valid), .in_sample(q_data[pick]), .now_ns,
    .status_valid(v_status_valid), .status(v_status), .status_source(v_status_source),
    .has_sample, .latest_seq, .latest_ts, .gap_pending, .missing_count
  );

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      samples_rejected   <= '0;
      last_sample_status <= SS_UNKNOWN_SOURCE;
    end else if (v_status_valid) begin
      last_sample_status <= v_status;
      if (v_status != SS_ACCEPTED && !(&samples_rejected)) samples_rejected <= samples_rejected + 1'b1;
    end
  end

  // ---------------------------------------------------------------- snapshot
  logic             snap_valid, skew_present, snap_taken;
  logic [TS_W-1:0]  snap_created_at_ns, skew_ns;
  fabric_validity_e fabric_validity, ingress_validity;
  source_validity_e src_validity [NUM_SRC];
  obs_reason_e      src_reason   [NUM_SRC];
  logic [TS_W-1:0]  src_age_ns   [NUM_SRC];
  logic [SEQ_W-1:0] src_seq      [NUM_SRC];
  logic [SEQ_W-1:0] snapshot_seq;

  fscp_snapshot_assembler #(.NUM_SRC(NUM_SRC)) u_snap (
    .clk, .rst_n, .snap_req(snap_cmd), .now_ns,
    .max_age_ns(src_age_cfg), .max_skew_ns(TS_W'(cfg_max_skew)),
    .has_sample, .latest_seq, .latest_ts, .gap_pending,
    .overflow_latched(q_ovf_latched),
    .snap_valid, .snap_created_at_ns, .fabric_validity, .ingress_validity,
    .src_validity, .src_reason, .src_age_ns, .src_seq, .skew_present, .skew_ns
  );

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      snap_taken   <= 1'b0;
      snapshot_seq <= '0;
    end else if (snap_valid) begin
      snap_taken   <= 1'b1;
      snapshot_seq <= snapshot_seq + 1'b1;
    end
  end

  data_validity_e state_validity;
  always_comb begin
    if (!snap_taken)                        state_validity = DV_MISSING;
    else case (ingress_validity)
      FV_VALID:    state_validity = DV_VALID;
      FV_DEGRADED: state_validity = DV_DEGRADED;
      default:     state_validity = DV_INVALID;
    endcase
  end

  // ---------------------------------------------------------------- supervisor
  logic              sup_healthy, deadline_met;
  logic [3:0]        fault_flags;
  logic [CNT_W-1:0]  deadline_misses;
  logic [31:0]       worst_job_cycles;
  logic              dec_valid;

  fscp_supervisor #(.CYC_W(32)) u_sup (
    .clk, .rst_n,
    .hb_min_cycles(cfg_hb_min), .hb_max_cycles(cfg_hb_max), .hb_kick,
    .deadline_cycles(cfg_deadline), .job_start(submit), .job_done(dec_valid),
    .supervisor_healthy(sup_healthy), .deadline_met, .fault_flags,
    .deadline_miss_count(deadline_misses), .worst_job_cycles
  );

  // ---------------------------------------------------------------- governor
  logic [REQID_W-1:0]  dec_req_id;
  logic [SEQ_W-1:0]    dec_state_seq;
  decision_kind_e      dec_kind;
  logic [REASON_W-1:0] dec_reason;
  logic [TS_W-1:0]     dec_decided_at_ns;

  fscp_command_governor u_gov (
    .clk, .rst_n,
    .req_valid(submit), .req_id(intent[15:0]),
    .state_seq(snapshot_seq), .state_ts_ns(snap_created_at_ns), .state_validity,
    .policy_permitted(intent[24]), .policy_constrained(intent[25]),
    .policy_reason(intent[23:16]),
    .supervisor_healthy(sup_healthy), .deadline_met,
    .now_ns, .max_state_age_ns(TS_W'(cfg_max_state_age)),
    .dec_valid, .dec_req_id, .dec_state_seq, .dec_kind, .dec_reason, .dec_decided_at_ns
  );

  // ---------------------------------------------------------------- mock boundary
  logic                mb_result_valid, rec_empty;
  boundary_status_e    mb_result, last_mb_result;
  logic [REQID_W-1:0]  rec_req_id;
  logic [SEQ_W-1:0]    rec_state_seq;
  decision_kind_e      rec_kind;
  logic [REASON_W-1:0] rec_reason;
  logic [CNT_W-1:0]    mb_recorded, mb_rejected;

  fscp_mock_output_boundary #(.AUTH_TAG(GOVERNOR_TAG), .DEPTH(REC_DEPTH)) u_mb (
    .clk, .rst_n,
    .in_valid(dec_valid), .in_issuer_tag(GOVERNOR_TAG),
    .in_req_id(dec_req_id), .in_state_seq(dec_state_seq), .in_kind(dec_kind),
    .in_reason(dec_reason), .in_decided_at_ns(dec_decided_at_ns),
    .now_ns, .max_decision_age_ns(TS_W'(cfg_max_dec_age)),
    .result_valid(mb_result_valid), .result(mb_result),
    .rec_rd_en(rec_pop), .rec_empty, .rec_req_id, .rec_state_seq, .rec_kind, .rec_reason,
    .recorded_count(mb_recorded), .rejected_count(mb_rejected)
  );

  always_ff @(posedge clk) begin
    if (!rst_n)               last_mb_result <= MB_NOT_PERMITTED;
    else if (mb_result_valid) last_mb_result <= mb_result;
  end

  // ---------------------------------------------------------------- reads
  logic [7:0] ovf8;
  always_comb begin
    ovf8 = '0;
    ovf8[NUM_SRC-1:0] = q_ovf_latched;
  end

  always_ff @(posedge clk) begin
    if (!rst_n)                              now_hi_latch <= '0;
    else if (reg_rd && reg_raddr == 8'h80)   now_hi_latch <= now_ns[63:32];
  end

  always_comb begin
    reg_rdata = 32'hBAD0_ADD0;
    case (reg_raddr)
      8'h00: reg_rdata = 32'h4653_4350;
      8'h1C: reg_rdata = cfg_max_state_age;
      8'h20: reg_rdata = cfg_max_dec_age;
      8'h24: reg_rdata = cfg_max_skew;
      8'h28: reg_rdata = cfg_hb_min;
      8'h2C: reg_rdata = cfg_hb_max;
      8'h30: reg_rdata = cfg_deadline;
      8'h34: reg_rdata = {31'b0, cfg_hold_drain};
      8'h80: reg_rdata = now_ns[31:0];
      8'h84: reg_rdata = now_hi_latch;
      8'h88: reg_rdata = {1'b0, 3'(last_mb_result), 1'b0, 3'(last_sample_status), ovf8,
                          2'b0, skew_present, rec_empty, fault_flags,
                          1'b0, deadline_met, sup_healthy, snap_taken,
                          2'(fabric_validity), 2'(ingress_validity)};
      8'h8C: reg_rdata = {6'b0, dec_reason, 2'(dec_kind), dec_req_id};
      8'h90: reg_rdata = dec_state_seq;
      8'h94: reg_rdata = samples_rejected;
      8'h98: reg_rdata = unknown_pushes;
      8'hBC: reg_rdata = inject_collisions;
      8'h9C: reg_rdata = mb_recorded;
      8'hA0: reg_rdata = mb_rejected;
      8'hA4: reg_rdata = deadline_misses;
      8'hA8: reg_rdata = skew_ns[31:0];
      8'hAC: reg_rdata = {6'b0, rec_reason, 2'(rec_kind), rec_req_id};
      8'hB0: reg_rdata = rec_state_seq;
      8'hB4: reg_rdata = worst_job_cycles;
      8'hB8: reg_rdata = snapshot_seq;
      default: begin
        for (int i = 0; i < NUM_SRC; i++) begin
          if (reg_raddr == 8'(32'h40 + 4*i)) reg_rdata = cfg_src_age[i];
          if (reg_raddr == 8'(32'hC0 + 4*i))
            reg_rdata = {8'b0, 8'(q_hwm[i]), 8'(q_depth[i]), 2'b0, q_ovf_latched[i],
                         3'(src_reason[i]), 2'(src_validity[i])};
          if (reg_raddr == 8'(32'hE0 + 4*i)) reg_rdata = src_seq[i];
        end
      end
    endcase
  end

  // ---------------------------------------------------------------- safety assertions
  // Simulation-only checks of the core's safety properties. They run in
  // every testbench (Verilator --assert) and are excluded from synthesis.
`ifndef SYNTHESIS
  // P1 (FSCP-F-002): every request gets exactly one decision, next cycle.
  a_one_decision_per_request: assert property (@(posedge clk) disable iff (!rst_n)
    submit |=> dec_valid);
  a_no_spontaneous_decision: assert property (@(posedge clk) disable iff (!rst_n)
    !submit |=> !dec_valid);

  // P2 (FSCP-S-001, F-009): ACCEPT/CONSTRAIN only with a healthy
  // supervisor, met deadline, and VALID state on the deciding cycle.
  a_permit_requires_health: assert property (@(posedge clk) disable iff (!rst_n)
    submit && (!sup_healthy || !deadline_met || state_validity != DV_VALID)
      |=> (dec_kind == DK_REJECT || dec_kind == DK_DEGRADED));

  // P3 (FSCP-SYS-003, F-001): the boundary records only governor
  // ACCEPT/CONSTRAIN decisions, at most one per cycle.
  a_record_only_from_governor: assert property (@(posedge clk) disable iff (!rst_n)
    (mb_recorded != $past(mb_recorded)) |->
      ($past(dec_valid) && ($past(dec_kind) == DK_ACCEPT || $past(dec_kind) == DK_CONSTRAIN)));
  a_record_increment_bounded: assert property (@(posedge clk) disable iff (!rst_n)
    (mb_recorded == $past(mb_recorded)) || (mb_recorded == $past(mb_recorded) + 1));

  // P4 (FSCP-S-001): no snapshot yet means state is never VALID.
  a_no_snapshot_not_valid: assert property (@(posedge clk) disable iff (!rst_n)
    !snap_taken |-> state_validity == DV_MISSING);

  // P5 (FSCP-RT-003/004): queues bounded, overflow latch never clears.
  for (genvar a = 0; a < NUM_SRC; a++) begin : g_q_assert
    a_queue_bounded: assert property (@(posedge clk) disable iff (!rst_n)
      q_depth[a] <= DEP_W'(FIFO_DEPTH));
    a_overflow_sticky: assert property (@(posedge clk) disable iff (!rst_n)
      $past(q_ovf_latched[a]) |-> q_ovf_latched[a]);
  end

  // P6 (FSCP-S-002): a latched heartbeat fault keeps the supervisor unhealthy.
  a_hb_fault_sticky: assert property (@(posedge clk) disable iff (!rst_n)
    (fault_flags[0] || fault_flags[1]) |=> !sup_healthy);
`endif

  // Signals intentionally not exposed yet (reserved register bits and
  // per-source detail kept for a future readout map).
  /* verilator lint_off UNUSEDSIGNAL */
  wire unused_ok = &{1'b0, smp_meta[31:18], smp_meta[7:4], intent[31:26],
                     v_status_source, skew_ns[63:32], src_age_ns[0], missing_count[0]};
  /* verilator lint_on UNUSEDSIGNAL */

endmodule
