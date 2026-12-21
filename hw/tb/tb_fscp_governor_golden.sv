// Golden-vector testbench: fscp_command_governor vs src/fscp/governor.py
// (vectors from hw/scripts/gen_governor_vectors.py), plus directed checks
// for RTL-only rules. Usage: +VECTORS=<file> (hw/run_sims.sh generates it).
`timescale 1ns/1ps
module tb_fscp_governor_golden;
  import fscp_pkg::*;

  logic clk = 0, rst_n = 0;
  always #5 clk = ~clk;

  logic                req_valid = 0;
  logic [REQID_W-1:0]  req_id = '0;
  logic [SEQ_W-1:0]    state_seq = '0;
  logic [TS_W-1:0]     state_ts_ns = '0;
  data_validity_e      state_validity = DV_INVALID;
  logic                policy_permitted = 0, policy_constrained = 0;
  logic [REASON_W-1:0] policy_reason = '0;
  logic                supervisor_healthy = 0, deadline_met = 0;
  logic [TS_W-1:0]     now_ns = '0, max_state_age_ns = '0;
  logic                dec_valid;
  logic [REQID_W-1:0]  dec_req_id;
  logic [SEQ_W-1:0]    dec_state_seq;
  decision_kind_e      dec_kind;
  logic [REASON_W-1:0] dec_reason;
  logic [TS_W-1:0]     dec_decided_at_ns;

  fscp_command_governor dut (.*);

  int errors = 0, n = 0;

  task automatic check(string what, longint got, longint exp);
    if (got !== exp) begin
      if (errors < 20) $display("FAIL vector %0d %s: got %0d expected %0d", n, what, got, exp);
      errors++;
    end
  endtask

  task automatic apply(longint ek, longint er);
    req_valid = 1;
    @(posedge clk); #1;
    req_valid = 0;
    check("dec_valid", dec_valid, 1);
    check("req_id", dec_req_id, req_id);
    check("state_seq", dec_state_seq, state_seq);
    check("decided_at", dec_decided_at_ns, now_ns);
    check("kind", dec_kind, ek);
    check("reason", dec_reason, er);
    @(posedge clk); #1;
    check("dec_valid pulse", dec_valid, 0);
  endtask

  initial begin
    string path;
    int fd, rc;
    longint f[13];

    if (!$value$plusargs("VECTORS=%s", path)) path = "build/hw/governor_golden.txt";
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open %s", path);

    #12 rst_n = 1; #1;
    check("reset kind fails closed", dec_kind, DK_REJECT);

    rc = $fscanf(fd, "%d %d %d %d %d %d %d %d %d %d %d %d %d",
                 f[0], f[1], f[2], f[3], f[4], f[5], f[6], f[7], f[8], f[9], f[10], f[11], f[12]);
    while (rc == 13) begin
      req_id             = REQID_W'(f[0]);
      state_seq          = SEQ_W'(f[1]);
      state_ts_ns        = TS_W'(f[2]);
      state_validity     = data_validity_e'(f[3]);
      policy_permitted   = f[4][0];
      policy_constrained = f[5][0];
      policy_reason      = REASON_W'(f[6]);
      supervisor_healthy = f[7][0];
      deadline_met       = f[8][0];
      now_ns             = TS_W'(f[9]);
      max_state_age_ns   = TS_W'(f[10]);
      apply(f[11], f[12]);
      n++;
      rc = $fscanf(fd, "%d %d %d %d %d %d %d %d %d %d %d %d %d",
                   f[0], f[1], f[2], f[3], f[4], f[5], f[6], f[7], f[8], f[9], f[10], f[11], f[12]);
    end
    $fclose(fd);

    // Directed (RTL-only): a policy reason below RC_POLICY_BASE could be
    // confused with a governor code, so it is treated as missing -> REJECT.
    state_validity = DV_VALID; supervisor_healthy = 1; deadline_met = 1;
    now_ns = 1000; state_ts_ns = 1000; max_state_age_ns = 10;
    policy_permitted = 1; policy_constrained = 0; policy_reason = RC_DEADLINE_MISSED;
    apply(DK_REJECT, RC_MISSING_POLICY_REASON);
    // Undefined validity encoding fails to DEGRADED / STATE_INVALID.
    state_validity = data_validity_e'(3'd7); policy_reason = RC_POLICY_BASE;
    apply(DK_DEGRADED, RC_STATE_INVALID);

    if (n == 0) begin $display("FAIL: no vectors read"); errors++; end
    if (errors == 0) $display("PASS tb_fscp_governor_golden (%0d vectors + 2 directed)", n);
    else $display("FAIL tb_fscp_governor_golden: %0d errors", errors);
    if (errors != 0) $fatal(1);
    $finish;
  end
endmodule
