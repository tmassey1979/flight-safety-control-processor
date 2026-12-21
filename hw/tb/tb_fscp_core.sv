// Integration testbench for fscp_core through its AXI4-Lite port only,
// i.e. exactly what R5F/A53 software would see on the K26.
// Covers: fail-closed start-up, ingress -> snapshot -> governor -> mock
// boundary flow, supervisor-driven rejection, and the absence of any
// software write path into the output boundary.
`timescale 1ns/1ps
module tb_fscp_core;
  import fscp_pkg::*;

  logic clk = 0, arst_n = 0;
  always #5 clk = ~clk;   // 100 MHz, matches NS_PER_CYCLE = 10

  logic [7:0]  s_axil_awaddr = '0, s_axil_araddr = '0;
  logic        s_axil_awvalid = 0, s_axil_wvalid = 0, s_axil_bready = 1;
  logic        s_axil_arvalid = 0, s_axil_rready = 1;
  logic [31:0] s_axil_wdata = '0;
  logic [3:0]  s_axil_wstrb = 4'hF;
  logic        s_axil_awready, s_axil_wready, s_axil_bvalid, s_axil_arready, s_axil_rvalid;
  logic [1:0]  s_axil_bresp, s_axil_rresp;
  logic [31:0] s_axil_rdata;

  logic    s_smp_valid = 0, s_smp_ready;
  sample_t s_smp_data = '0;
  fscp_core #(.NUM_SRC(4), .FIFO_DEPTH(4)) dut (.*);

  int errors = 0;
  task automatic check(string what, longint got, longint exp);
    if (got !== exp) begin
      $display("FAIL t=%0t %s: got 0x%0h expected 0x%0h", $time, what, got, exp);
      errors++;
    end
  endtask

  logic [1:0] last_bresp;
  task automatic axi_write(logic [7:0] addr, logic [31:0] data, logic [3:0] strb = 4'hF);
    @(posedge clk); #1;
    s_axil_awaddr = addr; s_axil_wdata = data; s_axil_wstrb = strb;
    s_axil_awvalid = 1; s_axil_wvalid = 1;
    do @(posedge clk); while (!(s_axil_awready && s_axil_wready));
    #1 s_axil_awvalid = 0; s_axil_wvalid = 0;
    while (!s_axil_bvalid) @(posedge clk);
    last_bresp = s_axil_bresp;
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

  task automatic read_now(output logic [63:0] t);
    logic [31:0] lo, hi;
    axi_read(8'h80, lo); axi_read(8'h84, hi);
    t = {hi, lo};
  endtask

  task automatic push(int src, int seq, logic [63:0] ts, bit integ = 1);
    axi_write(8'h08, 32'(seq));
    axi_write(8'h0C, ts[31:0]);
    axi_write(8'h10, ts[63:32]);
    axi_write(8'h14, {14'b0, integ, 1'b1, 8'd1, 4'b0, 4'(src)});
    axi_write(8'h04, 32'h1);
  endtask

  task automatic submit(int id, bit permitted, bit constrained, logic [7:0] reason);
    axi_write(8'h18, {6'b0, constrained, permitted, reason, 16'(id)});
    axi_write(8'h04, 32'h4);
  endtask

  logic [31:0] r, status;
  logic [63:0] t;

  initial begin
    repeat (3) @(posedge clk);
    arst_n = 1;
    repeat (5) @(posedge clk);

    axi_read(8'h00, r); check("ID", r, 32'h4653_4350);

    // ---- fail-closed start-up (FSCP-S-001) ----
    axi_read(8'h88, status);
    check("no snapshot yet", status[4], 0);
    check("supervisor unhealthy before heartbeat", status[5], 0);
    check("ingress validity reads INVALID", status[1:0], FV_INVALID);
    submit(1, 1, 0, RC_POLICY_BASE);
    axi_read(8'h8C, r);
    check("startup decision kind", r[17:16], DK_REJECT);
    check("startup decision reason", r[25:18], RC_SUPERVISOR_UNHEALTHY);
    axi_read(8'h9C, r); check("nothing recorded at startup", r, 0);

    // ---- configure and start heartbeat ----
    axi_write(8'h1C, 32'd1_000_000);   // max state age
    axi_write(8'h20, 32'd1_000_000);   // max decision age
    axi_write(8'h24, 32'd100_000);     // max skew
    axi_write(8'h28, 32'd0);           // hb min
    axi_write(8'h2C, 32'd2_000);       // hb max
    axi_write(8'h30, 32'd4);           // deadline cycles
    for (int i = 0; i < 4; i++) axi_write(8'(8'h40 + 4*i), 32'd1_000_000);
    axi_read(8'h1C, r); check("config read-back", r, 32'd1_000_000);
    axi_write(8'h04, 32'h8);           // kick
    axi_read(8'h88, status); check("supervisor healthy after kick", status[5], 1);

    // ---- ingress: all sources fresh ----
    read_now(t);
    for (int s = 0; s < 4; s++) push(s, 1, t);
    axi_write(8'h04, 32'h8);
    axi_write(8'h04, 32'h2);           // snapshot
    axi_read(8'h88, status);
    check("snapshot taken", status[4], 1);
    check("ingress VALID", status[1:0], FV_VALID);
    for (int s = 0; s < 4; s++) begin
      axi_read(8'(8'hC0 + 4*s), r);
      check($sformatf("src%0d VALID", s), r[1:0], SV_VALID);
      check($sformatf("src%0d reason FRESH", s), r[4:2], OR_FRESH);
    end

    // ---- governed accept / constrain / reject reach the boundary ----
    submit(10, 1, 0, RC_POLICY_BASE + 1);
    axi_read(8'h8C, r);
    check("accept kind", r[17:16], DK_ACCEPT);
    check("accept req id", r[15:0], 10);
    axi_read(8'h90, r); check("decision references snapshot seq", r, 1);
    submit(11, 1, 1, RC_POLICY_BASE + 2);
    submit(12, 0, 0, RC_POLICY_BASE + 3);
    axi_read(8'h8C, r); check("reject kind", r[17:16], DK_REJECT);
    axi_read(8'h88, status); check("boundary refused reject", status[30:28], MB_NOT_PERMITTED);
    axi_read(8'h9C, r); check("two decisions recorded", r, 2);
    axi_read(8'hAC, r); check("record 1 id", r[15:0], 10); check("record 1 kind", r[17:16], DK_ACCEPT);
    axi_write(8'h04, 32'h10);
    axi_read(8'hAC, r); check("record 2 id", r[15:0], 11); check("record 2 kind", r[17:16], DK_CONSTRAIN);
    axi_write(8'h04, 32'h8);

    // ---- sample faults are reported, not hidden ----
    push(0, 1, t);                     // duplicate sequence
    push(9, 1, t);                     // unknown source
    push(1, 2, t, 0);                  // integrity failure
    axi_read(8'h94, r); check("rejected samples counted", r, 2);
    axi_read(8'h98, r); check("unknown-source push counted", r, 1);
    axi_write(8'h04, 32'h8);

    // ---- PL stream ingress, collision, and overflow -> DEGRADED ----
    read_now(t);
    @(posedge clk); #1;
    for (int k = 0; k < 4; k++) begin   // stream: source 2, seq 2..5
      s_smp_valid = 1;
      s_smp_data = '{source_id: 4'd2, seq_num: 32'(2 + k), timestamp_ns: t,
                     payload_version: 8'd1, digest_present: 1'b1, integrity_ok: 1'b1};
      @(posedge clk); #1;
    end
    s_smp_valid = 0;
    repeat (4) @(posedge clk);
    axi_read(8'hE8, r); check("snapshot register holds old seq until next snapshot", r, 1);
    axi_write(8'h04, 32'h2);
    axi_read(8'hE8, r); check("src2 latest seq after stream", r, 5);
    // Collision: AXI push in the same cycle as a stream sample is refused.
    axi_write(8'h08, 32'd6); axi_write(8'h14, {14'b0, 1'b1, 1'b1, 8'd1, 4'b0, 4'd3});
    fork
      axi_write(8'h04, 32'h1);
      begin
        // hold the stream valid across the AXI write so they coincide
        s_smp_valid = 1;
        s_smp_data = '{source_id: 4'd1, seq_num: 32'd2, timestamp_ns: t,
                       payload_version: 8'd1, digest_present: 1'b1, integrity_ok: 1'b1};
        repeat (4) @(posedge clk);
        #1 s_smp_valid = 0;
      end
    join
    axi_read(8'hBC, r); check("inject collision counted", r, 1);
    // Overflow: hold the drain, stream 6 samples into a depth-4 queue.
    axi_write(8'h34, 32'h1);
    @(posedge clk); #1;
    for (int k = 0; k < 6; k++) begin
      s_smp_valid = 1;
      s_smp_data = '{source_id: 4'd0, seq_num: 32'(10 + k), timestamp_ns: t,
                     payload_version: 8'd1, digest_present: 1'b1, integrity_ok: 1'b1};
      @(posedge clk); #1;
    end
    s_smp_valid = 0;
    axi_read(8'hC0, r);
    check("src0 queue depth at capacity", r[15:8], 4);
    check("src0 overflow latched", r[5], 1);
    axi_write(8'h34, 32'h0);
    axi_write(8'h04, 32'h8);
    axi_write(8'h04, 32'h2);
    axi_read(8'h88, status);
    check("overflow latches ingress DEGRADED", status[1:0], FV_DEGRADED);
    check("overflow bit in status", status[16], 1);
    submit(30, 1, 0, RC_POLICY_BASE);
    axi_read(8'h8C, r);
    check("degraded ingress -> DEGRADED decision", r[17:16], DK_DEGRADED);
    check("degraded reason", r[25:18], RC_STATE_DEGRADED);
    axi_write(8'h04, 32'h8);

    // ---- no software path into the boundary (FSCP-SYS-003, F-001) ----
    for (int a = 0; a < 256; a += 4)
      if (a != 8'h04 && a != 8'h34) axi_write(8'(a), 32'hFFFF_FFFF);
    axi_read(8'h9C, r); check("blind register writes record nothing", r, 2);
    axi_write(8'h1C, 32'h1, 4'h3);
    check("partial-strobe write refused", last_bresp, 2'b10);

    // ---- supervisor loss forces rejection ----
    axi_write(8'h28, 32'd0);           // restore hb min after the blind writes
    axi_write(8'h2C, 32'd50);          // tighten window, then stop kicking
    axi_write(8'h04, 32'h8);
    repeat (100) @(posedge clk);
    axi_read(8'h88, status);
    check("supervisor unhealthy after missed heartbeat", status[5], 0);
    check("late fault flagged", status[9], 1);
    submit(20, 1, 0, RC_POLICY_BASE);
    axi_read(8'h8C, r);
    check("unhealthy -> REJECT", r[17:16], DK_REJECT);
    check("unhealthy reason", r[25:18], RC_SUPERVISOR_UNHEALTHY);
    axi_read(8'h9C, r); check("still only two records", r, 2);

    if (errors == 0) $display("PASS tb_fscp_core");
    else $display("FAIL tb_fscp_core: %0d errors", errors);
    if (errors != 0) $fatal(1);
    $finish;
  end

  initial begin
    #5ms $display("FAIL tb_fscp_core: timeout"); $fatal(1);
  end
endmodule
