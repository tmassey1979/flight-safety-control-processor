// Replays a cycle-by-cycle input trace (hw/scripts/gen_core_trace.py) on
// fscp_core and prints the AXI-visible outputs of every cycle. The same
// trace is replayed on the C# chip emulator and the outputs are diffed by
// hw/run_sims.sh. Usage: +TRACE=<in> +OUT=<out>
`timescale 1ns/1ps
module tb_fscp_core_trace;
  import fscp_pkg::*;
  logic clk = 0;
  always #5 clk = ~clk;

  logic        arst_n = 0;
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

  fscp_core #(.NUM_SRC(4), .FIFO_DEPTH(8), .REC_DEPTH(16), .NS_PER_CYCLE(10)) dut (.*);

  initial begin
    string tpath, opath;
    int fi, fo, rc, n;
    int a_rst, awv, wv, brdy, arv, rrdy, sv, src, ver, dig, integ;
    logic [31:0] awaddr, wdata, wstrb, araddr, seq;
    logic [63:0] ts;
    logic awr, arr;
    if (!$value$plusargs("TRACE=%s", tpath)) $fatal(1, "need +TRACE");
    if (!$value$plusargs("OUT=%s", opath)) $fatal(1, "need +OUT");
    fi = $fopen(tpath, "r"); fo = $fopen(opath, "w");
    if (fi == 0 || fo == 0) $fatal(1, "cannot open trace files");
    n = 0;
    @(posedge clk); #1;
    rc = $fscanf(fi, "%d %d %d %h %h %h %d %d %h %d %d %d %d %h %d %d %d",
                 a_rst, awv, wv, awaddr, wdata, wstrb, brdy, arv, araddr, rrdy, sv, src, seq, ts, ver, dig, integ);
    while (rc == 17) begin
      arst_n = a_rst[0];
      s_axil_awvalid = awv[0]; s_axil_wvalid = wv[0]; s_axil_awaddr = awaddr[7:0];
      s_axil_wdata = wdata; s_axil_wstrb = wstrb[3:0]; s_axil_bready = brdy[0];
      s_axil_arvalid = arv[0]; s_axil_araddr = araddr[7:0]; s_axil_rready = rrdy[0];
      s_smp_valid = sv[0];
      s_smp_data = '{source_id: 4'(src), seq_num: seq, timestamp_ns: ts,
                     payload_version: 8'(ver), digest_present: dig[0], integrity_ok: integ[0]};
      #1;
      awr = s_axil_awready; arr = s_axil_arready;
      @(posedge clk); #1;
      $fdisplay(fo, "%0d %0d %0d %0d %0d %0d %08h", n, awr, arr, s_axil_bvalid, s_axil_bresp,
                s_axil_rvalid, s_axil_rdata);
      n++;
      rc = $fscanf(fi, "%d %d %d %h %h %h %d %d %h %d %d %d %d %h %d %d %d",
                   a_rst, awv, wv, awaddr, wdata, wstrb, brdy, arv, araddr, rrdy, sv, src, seq, ts, ver, dig, integ);
    end
    $fclose(fi); $fclose(fo);
    $display("tb_fscp_core_trace: replayed %0d cycles", n);
    $finish;
  end
endmodule
