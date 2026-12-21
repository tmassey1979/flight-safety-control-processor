// Golden-vector testbench: fscp_mixer vs src/fscp/flight/fixed_mixer.py (bit exact).
// Usage: +VECTORS=<file> (hw/run_sims.sh generates it).
`timescale 1ns/1ps
module tb_fscp_mixer_golden;
  import fscp_flight_pkg::*;
  logic clk = 0, rst_n = 0;
  always #5 clk = ~clk;

  logic start = 0;
  logic signed [31:0] thrust, tau_l, tau_m, tau_n, t_max;
  logic [2:0] layout_code;
  logic [3:0] motor_count;
  logic [7:0] failed_mask;
  logic done, saturated, layout_valid, reconfig_ok;
  logic signed [N_SLOTS-1:0][31:0] motor;

  fscp_mixer dut (.*);

  int fd, n = 0, errors = 0, max_cycles = 0;
  int code, cnt, mask, thr, tl, tm, tn, tmx, es, elv, erok;
  int em[8];

  initial begin
    string path;
    if (!$value$plusargs("VECTORS=%s", path)) $fatal(1, "need +VECTORS");
    fd = $fopen(path, "r");
    if (fd == 0) $fatal(1, "cannot open %s", path);
    repeat (3) @(posedge clk);
    rst_n = 1;
    while ($fscanf(fd, "%d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d",
                   code, cnt, mask, thr, tl, tm, tn, tmx,
                   em[0], em[1], em[2], em[3], em[4], em[5], em[6], em[7], es, elv, erok) == 19) begin
      int cyc = 0;
      layout_code = 3'(code); motor_count = 4'(cnt); failed_mask = 8'(mask);
      thrust = thr; tau_l = tl; tau_m = tm; tau_n = tn; t_max = tmx;
      @(negedge clk) start = 1;
      @(negedge clk) start = 0;
      while (!done) begin @(negedge clk); cyc++; if (cyc > 200) $fatal(1, "vector %0d: no done", n); end
      if (cyc > max_cycles) max_cycles = cyc;
      for (int i = 0; i < 8; i++)
        if (motor[i] !== em[i]) begin
          if (errors < 20) $display("FAIL vector %0d motor %0d: got %0d expected %0d", n, i, motor[i], em[i]);
          errors++;
        end
      if (saturated !== es[0] || layout_valid !== elv[0] || reconfig_ok !== erok[0]) begin
        if (errors < 20) $display("FAIL vector %0d flags: sat %0b/%0d valid %0b/%0d reconfig %0b/%0d",
                                  n, saturated, es, layout_valid, elv, reconfig_ok, erok);
        errors++;
      end
      n++;
    end
    if (n == 0) $fatal(1, "no vectors read");
    if (errors) $fatal(1, "tb_fscp_mixer_golden: %0d mismatches in %0d vectors", errors, n);
    $display("PASS tb_fscp_mixer_golden (%0d vectors, worst case %0d cycles)", n, max_cycles);
    $finish;
  end
endmodule
