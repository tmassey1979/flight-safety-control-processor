// Self-checking testbench for fscp_bounded_fifo.
// Compares the DUT cycle-by-cycle against a behavioral queue model with
// the same documented semantics. Prints PASS/FAIL; exits non-zero on fail.
`timescale 1ns/1ps
module tb_fscp_bounded_fifo;
  localparam int WIDTH = 16;
  localparam int DEPTH = 4;
  localparam int DEP_W = $clog2(DEPTH+1);

  logic clk = 0, rst_n = 0;
  logic wr_en = 0, rd_en = 0;
  logic [WIDTH-1:0] wr_data = '0;
  logic wr_accepted, wr_overflow, empty, full, overflow_latched;
  logic [WIDTH-1:0] rd_data;
  logic [DEP_W-1:0] depth, high_watermark;
  logic [31:0] accepted_count, overflow_count;

  fscp_bounded_fifo #(.WIDTH(WIDTH), .DEPTH(DEPTH)) dut (.*);

  always #5 clk = ~clk;

  // Reference model
  logic [WIDTH-1:0] q[$];
  int m_hwm = 0, m_acc = 0, m_ovf = 0;
  bit m_latched = 0;
  int errors = 0;

  task automatic check(string what, longint got, longint exp);
    if (got !== exp) begin
      $display("FAIL t=%0t %s: got %0d expected %0d", $time, what, got, exp);
      errors++;
    end
  endtask

  task automatic step(bit w, bit r, logic [WIDTH-1:0] d);
    bit exp_w, exp_ovf, exp_r;
    wr_en = w; rd_en = r; wr_data = d;
    #1;
    exp_w   = w && (q.size() < DEPTH);
    exp_ovf = w && !exp_w;
    exp_r   = r && (q.size() > 0);
    check("wr_accepted", wr_accepted, exp_w);
    check("wr_overflow", wr_overflow, exp_ovf);
    if (exp_r) check("rd_data", rd_data, q[0]);
    @(posedge clk); #1;
    if (exp_r) void'(q.pop_front());
    if (exp_w) begin q.push_back(d); m_acc++; end
    if (exp_ovf) begin m_ovf++; m_latched = 1; end
    if (q.size() > m_hwm) m_hwm = q.size();
    check("depth", depth, q.size());
    check("empty", empty, q.size() == 0);
    check("full", full, q.size() == DEPTH);
    check("high_watermark", high_watermark, m_hwm);
    check("accepted_count", accepted_count, m_acc);
    check("overflow_count", overflow_count, m_ovf);
    check("overflow_latched", overflow_latched, m_latched);
  endtask

  initial begin
    // Reset state: empty, no overflow, nothing latched.
    #12 rst_n = 1; #1;
    check("reset depth", depth, 0);
    check("reset latched", overflow_latched, 0);

    // Directed: fill to capacity, then overflow without losing contents.
    for (int i = 0; i < DEPTH; i++) step(1, 0, 16'h100 + i);
    check("not latched before overflow", overflow_latched, 0);
    step(1, 0, 16'hDEAD);                 // overflow
    step(1, 1, 16'hBEEF);                 // push while full + pop: still overflow
    // Remaining contents must be the original samples in order.
    for (int i = 1; i < DEPTH; i++) step(0, 1, '0);
    step(0, 1, '0);                       // pop on empty: no-op
    check("latched persists after drain", overflow_latched, 1);

    // Randomized: 5000 cycles.
    for (int i = 0; i < 5000; i++) step($urandom_range(0, 1), $urandom_range(0, 1), WIDTH'($urandom));

    if (errors == 0) $display("PASS tb_fscp_bounded_fifo (accepted=%0d overflow=%0d hwm=%0d)", m_acc, m_ovf, m_hwm);
    else $display("FAIL tb_fscp_bounded_fifo: %0d errors", errors);
    if (errors != 0) $fatal(1);
    $finish;
  end
endmodule
