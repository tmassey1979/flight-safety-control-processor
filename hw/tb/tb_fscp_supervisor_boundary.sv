// Directed negative-path tests for fscp_supervisor and
// fscp_mock_output_boundary (FSCP-F-005, FSCP-F-006, FSCP-S-001, FSCP-S-002).
`timescale 1ns/1ps
module tb_fscp_supervisor_boundary;
  import fscp_pkg::*;

  logic clk = 0, rst_n = 0;
  always #5 clk = ~clk;
  int errors = 0;

  task automatic check(string what, longint got, longint exp);
    if (got !== exp) begin
      $display("FAIL t=%0t %s: got %0d expected %0d", $time, what, got, exp);
      errors++;
    end
  endtask

  task automatic tick(int n = 1);
    repeat (n) @(posedge clk);
    #1;
  endtask

  // ---------------- supervisor ----------------
  logic [31:0] hb_min_cycles = 4, hb_max_cycles = 10, deadline_cycles = 5;
  logic hb_kick = 0, job_start = 0, job_done = 0;
  logic supervisor_healthy, deadline_met;
  logic [3:0] fault_flags;
  logic [31:0] deadline_miss_count, worst_job_cycles;

  fscp_supervisor u_sup (.*);

  task automatic kick(); hb_kick = 1; tick(); hb_kick = 0; endtask
  task automatic reset_all(); rst_n = 0; tick(2); rst_n = 1; tick(); endtask

  // ---------------- boundary ----------------
  logic                in_valid = 0;
  logic [3:0]          in_issuer_tag = 4'hA;
  logic [REQID_W-1:0]  in_req_id = '0;
  logic [SEQ_W-1:0]    in_state_seq = '0;
  decision_kind_e      in_kind = DK_ACCEPT;
  logic [REASON_W-1:0] in_reason = RC_POLICY_BASE;
  logic [TS_W-1:0]     in_decided_at_ns = '0, now_ns = '0, max_decision_age_ns = 64'd100;
  logic                result_valid, rec_rd_en = 0, rec_empty;
  boundary_status_e    result;
  logic [REQID_W-1:0]  rec_req_id;
  logic [SEQ_W-1:0]    rec_state_seq;
  decision_kind_e      rec_kind;
  logic [REASON_W-1:0] rec_reason;
  logic [CNT_W-1:0]    recorded_count, rejected_count;

  fscp_mock_output_boundary #(.AUTH_TAG(4'hA), .DEPTH(2)) u_mb (.*);

  task automatic offer(logic [3:0] tag, decision_kind_e k, logic [REASON_W-1:0] r,
                       longint decided, longint now, boundary_status_e exp, string what);
    in_issuer_tag = tag; in_kind = k; in_reason = r;
    in_decided_at_ns = TS_W'(decided); now_ns = TS_W'(now);
    in_req_id = in_req_id + 1;
    in_valid = 1; tick(); in_valid = 0;
    check({"boundary ", what}, result, exp);
  endtask

  initial begin
    reset_all();
    // Unknown is not healthy: no kick yet.
    check("healthy before first kick", supervisor_healthy, 0);
    tick(4); kick();
    tick();
    check("healthy after in-window kick", supervisor_healthy, 1);
    for (int i = 0; i < 3; i++) begin tick(5); kick(); end
    check("healthy with periodic kicks", supervisor_healthy, 1);
    check("no faults", fault_flags, 0);
    // Late heartbeat
    tick(12);
    check("late -> unhealthy", supervisor_healthy, 0);
    check("late flag", fault_flags[1], 1);
    kick(); tick(5); kick();
    check("late fault is latched", supervisor_healthy, 0);

    // Early heartbeat
    reset_all(); tick(4); kick(); tick(1); kick(); tick();
    check("early -> unhealthy", supervisor_healthy, 0);
    check("early flag", fault_flags[0], 1);

    // Deadline: met, then missed, then overlap
    reset_all();
    job_start = 1; tick(); job_start = 0; tick(3); job_done = 1; tick(); job_done = 0;
    check("deadline met", deadline_met, 1);
    check("worst job cycles recorded", worst_job_cycles, 3);
    job_start = 1; tick(); job_start = 0; tick(8);
    check("deadline missed", deadline_met, 0);
    check("miss counted", deadline_miss_count, 1);
    check("deadline flag", fault_flags[2], 1);
    reset_all();
    job_start = 1; tick(); tick(); job_start = 1; tick(); job_start = 0;
    check("overlap flag", fault_flags[3], 1);
    check("overlap -> deadline not met", deadline_met, 0);

    // ---------------- boundary negative paths ----------------
    offer(4'h3, DK_ACCEPT,    RC_POLICY_BASE, 1000, 1000, MB_UNAUTHORIZED,  "foreign issuer");
    offer(4'hA, DK_ACCEPT,    8'h00,          1000, 1000, MB_MALFORMED,     "no reason");
    offer(4'hA, DK_ACCEPT,    RC_POLICY_BASE, 1000, 1200, MB_STALE,         "too old");
    offer(4'hA, DK_ACCEPT,    RC_POLICY_BASE, 1300, 1200, MB_STALE,         "future decision");
    offer(4'hA, DK_REJECT,    RC_POLICY_BASE, 1000, 1000, MB_NOT_PERMITTED, "reject kind");
    offer(4'hA, DK_DEGRADED,  RC_DEADLINE_MISSED, 1000, 1000, MB_NOT_PERMITTED, "degraded kind");
    check("nothing recorded yet", rec_empty, 1);
    offer(4'hA, DK_ACCEPT,    RC_POLICY_BASE, 1000, 1050, MB_RECORDED,      "accept");
    offer(4'hA, DK_CONSTRAIN, RC_POLICY_BASE+1, 1000, 1100, MB_RECORDED,    "constrain at age limit");
    offer(4'hA, DK_ACCEPT,    RC_POLICY_BASE, 1000, 1000, MB_FULL,          "buffer full");
    check("recorded count", recorded_count, 2);
    check("rejected count", rejected_count, 7);
    check("first record kind", rec_kind, DK_ACCEPT);
    rec_rd_en = 1; tick(); rec_rd_en = 0;
    check("second record kind", rec_kind, DK_CONSTRAIN);
    check("second record reason", rec_reason, RC_POLICY_BASE + 1);

    if (errors == 0) $display("PASS tb_fscp_supervisor_boundary");
    else $display("FAIL tb_fscp_supervisor_boundary: %0d errors", errors);
    if (errors != 0) $fatal(1);
    $finish;
  end
endmodule
