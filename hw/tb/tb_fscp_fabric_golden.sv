// Golden-vector testbench: sample validator + snapshot assembler vs the
// Python reference model (vectors from hw/scripts/gen_fabric_vectors.py).
// Usage: +VECTORS=<file>. Prints PASS/FAIL; exits non-zero on fail.
`timescale 1ns/1ps
module tb_fscp_fabric_golden;
  import fscp_pkg::*;
  localparam int NUM_SRC = 4;

  logic clk = 0, rst_n = 0;
  always #5 clk = ~clk;

  logic             in_valid = 0;
  sample_t          in_sample = '0;
  logic [TS_W-1:0]  now_ns = '0;
  logic             status_valid;
  sample_status_e   status;
  logic [SRC_W-1:0] status_source;
  logic [NUM_SRC-1:0] has_sample, gap_pending;
  logic [SEQ_W-1:0] latest_seq [NUM_SRC];
  logic [TS_W-1:0]  latest_ts  [NUM_SRC];
  logic [CNT_W-1:0] missing_count [NUM_SRC];

  fscp_sample_validator #(.NUM_SRC(NUM_SRC)) u_val (.*);

  logic             snap_req = 0;
  logic [TS_W-1:0]  max_age_ns [NUM_SRC];
  logic [TS_W-1:0]  max_skew_ns = 64'd3000;
  logic [NUM_SRC-1:0] overflow_latched = '0;
  logic             snap_valid, skew_present;
  logic [TS_W-1:0]  snap_created_at_ns, skew_ns;
  fabric_validity_e fabric_validity, ingress_validity;
  source_validity_e src_validity [NUM_SRC];
  obs_reason_e      src_reason   [NUM_SRC];
  logic [TS_W-1:0]  src_age_ns   [NUM_SRC];
  logic [SEQ_W-1:0] src_seq      [NUM_SRC];

  // Must match MAX_AGE_NS in gen_fabric_vectors.py
  assign max_age_ns[0] = 64'd1000;
  assign max_age_ns[1] = 64'd2000;
  assign max_age_ns[2] = 64'd5000;
  assign max_age_ns[3] = 64'd20000;

  fscp_snapshot_assembler #(.NUM_SRC(NUM_SRC)) u_snap (.*);

  int errors = 0, n_ingest = 0, n_snap = 0, line = 0;

  task automatic check(string what, longint got, longint exp);
    if (got !== exp) begin
      if (errors < 20) $display("FAIL line %0d %s: got %0d expected %0d", line, what, got, exp);
      errors++;
    end
  endtask

  initial begin
    string path;
    int fd, rc;
    string kind;
    longint a, b, c, d, e, f, g, h;
    longint ev, er, es, ea;

    if (!$value$plusargs("VECTORS=%s", path)) path = "build/hw/fabric_golden.txt";
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open %s", path);

    #12 rst_n = 1;
    @(posedge clk); #1;
    // Reset must not read as healthy (FSCP-S-001).
    check("reset fabric_validity", fabric_validity, FV_INVALID);

    while (!$feof(fd)) begin
      rc = $fscanf(fd, "%s", kind);
      if (rc != 1) break;
      line++;
      if (kind == "I") begin
        rc = $fscanf(fd, "%d %d %d %d %d %d %d %d", a, b, c, d, e, f, g, h);
        // Assign the whole struct at once (field-wise writes from a
        // procedural TB block are not reliably propagated by all simulators).
        in_sample = '{source_id: SRC_W'(a), seq_num: SEQ_W'(b),
                      timestamp_ns: TS_W'(c), payload_version: VER_W'(d),
                      digest_present: e[0], integrity_ok: f[0]};
        now_ns   = TS_W'(g);
        in_valid = 1;
        @(posedge clk); #1;
        in_valid = 0;
        check("status_valid", status_valid, 1);
        check("status", status, h);
        n_ingest++;
      end else begin
        rc = $fscanf(fd, "%d %d %d %d", a, b, c, d);
        now_ns   = TS_W'(a);
        snap_req = 1;
        @(posedge clk); #1;
        snap_req = 0;
        check("snap_valid", snap_valid, 1);
        check("fabric_validity", fabric_validity, b);
        check("skew_present", skew_present, c);
        if (c != 0) check("skew_ns", skew_ns, d);
        for (int i = 0; i < NUM_SRC; i++) begin
          rc = $fscanf(fd, "%d %d %d %d", ev, er, es, ea);
          check($sformatf("src%0d validity", i), src_validity[i], ev);
          check($sformatf("src%0d reason", i), src_reason[i], er);
          if (ev != SV_MISSING) check($sformatf("src%0d seq", i), src_seq[i], es);
          if (ev == SV_VALID || ev == SV_STALE)
            check($sformatf("src%0d age", i), src_age_ns[i], ea);
        end
        n_snap++;
      end
    end
    $fclose(fd);

    if (n_ingest == 0 || n_snap == 0) begin
      $display("FAIL: no vectors read"); errors++;
    end
    if (errors == 0) $display("PASS tb_fscp_fabric_golden (%0d samples, %0d snapshots)", n_ingest, n_snap);
    else $display("FAIL tb_fscp_fabric_golden: %0d errors", errors);
    if (errors != 0) $fatal(1);
    $finish;
  end
endmodule
