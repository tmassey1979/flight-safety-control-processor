// Randomized stress test for fscp_core. The core's built-in safety
// assertions (fscp_core.sv, "safety assertions") are the main checker;
// this bench drives random stream ingress, random AXI traffic
// (heartbeats, snapshots, intent requests, config, drain holds) and
// then checks end-of-run accounting through AXI.
// Usage: +SEED=<n> +OPS=<n>
`timescale 1ns/1ps
module tb_fscp_core_stress;
  import fscp_pkg::*;

  logic clk = 0, arst_n = 0;
  always #5 clk = ~clk;

  logic [7:0]  s_axil_awaddr = '0, s_axil_araddr = '0;
  logic        s_axil_awvalid = 0, s_axil_wvalid = 0, s_axil_bready = 1;
  logic        s_axil_arvalid = 0, s_axil_rready = 1;
  logic [31:0] s_axil_wdata = '0;
  logic [3:0]  s_axil_wstrb = 4'hF;
  logic        s_axil_awready, s_axil_wready, s_axil_bvalid, s_axil_arready, s_axil_rvalid;
  logic [1:0]  s_axil_bresp, s_axil_rresp;
  logic [31:0] s_axil_rdata;
  logic        s_smp_valid = 0, s_smp_ready;
  sample_t     s_smp_data = '0;

  fscp_core #(.NUM_SRC(4), .FIFO_DEPTH(4)) dut (.*);

  int errors = 0;
  task automatic check(string what, longint got, longint exp);
    if (got !== exp) begin
      $display("FAIL %s: got %0d expected %0d", what, got, exp);
      errors++;
    end
  endtask

  task automatic axi_write(logic [7:0] addr, logic [31:0] data);
    @(posedge clk); #1;
    s_axil_awaddr = addr; s_axil_wdata = data; s_axil_awvalid = 1; s_axil_wvalid = 1;
    do @(posedge clk); while (!(s_axil_awready && s_axil_wready));
    #1 s_axil_awvalid = 0; s_axil_wvalid = 0;
    while (!s_axil_bvalid) @(posedge clk);
    @(posedge clk); #1;
  endtask

  task automatic axi_read(logic [7:0] addr, output logic [31:0] data);
    @(posedge clk); #1;
    s_axil_araddr = addr; s_axil_arvalid = 1;
    do @(posedge clk); while (!s_axil_arready);
    #1 s_axil_arvalid = 0;
    while (!s_axil_rvalid) @(posedge clk);
    data = s_axil_rdata;
    @(posedge clk); #1;
  endtask

  // Monitor: count every decision reaching the boundary, by outcome.
  int n_submits = 0, n_dec = 0, n_permit_kind = 0;
  int reason_hist [256];
  always @(posedge clk) begin
    if (dut.dec_valid) reason_hist[dut.dec_reason]++;
    if (dut.dec_valid) begin
      n_dec++;
      if (dut.dec_kind == DK_ACCEPT || dut.dec_kind == DK_CONSTRAIN) n_permit_kind++;
    end
  end

  // Stream ingress driver
  bit   stop_stream = 0;
  int   seq [4] = '{0, 0, 0, 0};
  logic [63:0] last_ts [4] = '{0, 0, 0, 0};
  int   seed = 1, ops = 3000;

  initial begin
    @(posedge arst_n);
    while (!stop_stream) begin
      @(posedge clk); #1;
      if ($urandom_range(0, 99) < 30) begin
        int src, roll;
        logic [63:0] ts;
        src  = $urandom_range(0, 99) < 3 ? 7 : $urandom_range(0, 3);
        roll = $urandom_range(0, 99);
        if (src < 4) seq[src] += (roll < 8) ? 0 : (roll < 10 ? 3 : 1);
        // Mostly monotonic timestamps; ~3% deliberate regressions.
        ts = dut.now_ns;
        ts = ts - ((ts > 200) ? 64'($urandom_range(0, 200)) : 64'd0);
        if (src < 4) begin
          if ($urandom_range(0, 99) < 3 && last_ts[src] > 100)
            ts = last_ts[src] - 64'($urandom_range(1, 100));
          else if (ts < last_ts[src]) ts = last_ts[src];
          last_ts[src] = ts;
        end
        s_smp_valid = 1;
        s_smp_data = '{source_id: 4'(src), seq_num: 32'(src < 4 ? seq[src] : 1),
                       timestamp_ns: ts,
                       payload_version: 8'($urandom_range(0, 99) < 2 ? 0 : 1),
                       digest_present: 1'b1,
                       integrity_ok: $urandom_range(0, 99) >= 2};
      end else begin
        s_smp_valid = 0;
      end
    end
    s_smp_valid = 0;
  end

  initial begin
    logic [31:0] r, rec, rej;
    void'($value$plusargs("SEED=%d", seed));
    void'($value$plusargs("OPS=%d", ops));
    void'($urandom(seed));

    repeat (3) @(posedge clk);
    arst_n = 1;
    repeat (3) @(posedge clk);

    axi_write(8'h1C, 32'd200_000);
    axi_write(8'h20, 32'd200_000);
    axi_write(8'h24, 32'd40_000);
    axi_write(8'h28, 32'd0);
    axi_write(8'h2C, 32'd3000);
    axi_write(8'h30, 32'd4);
    for (int i = 0; i < 4; i++) axi_write(8'(8'h40 + 4*i), 32'd50_000);

    for (int i = 0; i < ops; i++) begin
      int op;
      bit fault_phase;
      // First 80%: no latched-fault injection, so permitted decisions occur.
      // Last 20%: drain holds (queue overflow) and long idles (missed
      // heartbeats) that latch faults for the rest of the run.
      fault_phase = (i >= (ops * 4) / 5);
      op = $urandom_range(0, 99);
      if (!fault_phase && (op >= 90 && op < 96)) op = 0;
      if (!fault_phase && op >= 96) op = 97;
      if (op < 35)      axi_write(8'h04, 32'h8);                       // heartbeat
      else if (op < 55) axi_write(8'h04, 32'h2);                       // snapshot
      else if (op < 85) begin                                          // intent
        axi_write(8'h18, {6'b0, 1'($urandom), 1'($urandom_range(0, 3) != 0),
                          8'($urandom_range(0, 9) == 0 ? 8'h05 : 8'h40 + $urandom_range(0, 7)),
                          16'(i)});
        axi_write(8'h04, 32'h4);
        n_submits++;
      end
      else if (op < 90) axi_write(8'h04, 32'h10);                      // pop record
      else if (op < 93) axi_write(8'h34, 32'($urandom_range(0, 1)));   // drain hold
      else if (op < 96) begin                                          // AXI sample inject
        axi_write(8'h08, 32'($urandom_range(0, 50)));
        axi_write(8'h0C, dut.now_ns[31:0]);
        axi_write(8'h10, dut.now_ns[63:32]);
        axi_write(8'h14, {14'b0, 1'b1, 1'b1, 8'd1, 4'b0, 4'($urandom_range(0, 4))});
        axi_write(8'h04, 32'h1);
      end
      else if (op == 97) repeat ($urandom_range(10, 200)) @(posedge clk);  // short idle
      else repeat ($urandom_range(2000, 5000)) @(posedge clk);          // long idle (may miss heartbeat)
    end
    axi_write(8'h34, 32'h0);
    stop_stream = 1;
    repeat (20) @(posedge clk);

    axi_read(8'h9C, rec);
    axi_read(8'hA0, rej);
    check("every request decided", n_dec, n_submits);
    if (rec == 0) begin
      $display("FAIL stress run never reached a recorded decision (stimulus too weak)"); errors++;
    end
    check("boundary saw every decision", rec + rej, n_submits);
    if (rec > n_permit_kind) begin
      $display("FAIL more records (%0d) than permit decisions (%0d)", rec, n_permit_kind); errors++;
    end

    if ($test$plusargs("HIST"))
      for (int k = 0; k < 256; k++) if (reason_hist[k] != 0) $display("  reason 0x%02h: %0d", k, reason_hist[k]);
    if (errors == 0)
      $display("PASS tb_fscp_core_stress (seed=%0d ops=%0d submits=%0d recorded=%0d rejected=%0d)",
               seed, ops, n_submits, rec, rej);
    else $display("FAIL tb_fscp_core_stress: %0d errors", errors);
    if (errors != 0) $fatal(1);
    $finish;
  end
endmodule
