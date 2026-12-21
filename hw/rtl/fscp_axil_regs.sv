// Minimal AXI4-Lite slave front end (32-bit data, one outstanding
// transaction per channel). Converts AXI handshakes into simple register
// write/read strobes; register decode lives in fscp_core.
//
// Intended to sit on a Zynq UltraScale+ PS master port (e.g. M_AXI_HPM0_FPD
// / M_AXI_HPM0_LPD) so the R5F and A53 can configure and observe the
// fabric. Byte strobes are honoured only as "all or nothing": partial
// writes are refused with SLVERR so a register is never half-updated.
//
// Traceability: FSCP-PROT-001 (K26 mapping), FSCP-RT-003 (observability)
module fscp_axil_regs #(
  parameter int ADDR_W = 8
) (
  input  logic              clk,
  input  logic              rst_n,

  input  logic [ADDR_W-1:0] s_axil_awaddr,
  input  logic              s_axil_awvalid,
  output logic              s_axil_awready,
  input  logic [31:0]       s_axil_wdata,
  input  logic [3:0]        s_axil_wstrb,
  input  logic              s_axil_wvalid,
  output logic              s_axil_wready,
  output logic [1:0]        s_axil_bresp,
  output logic              s_axil_bvalid,
  input  logic              s_axil_bready,
  input  logic [ADDR_W-1:0] s_axil_araddr,
  input  logic              s_axil_arvalid,
  output logic              s_axil_arready,
  output logic [31:0]       s_axil_rdata,
  output logic [1:0]        s_axil_rresp,
  output logic              s_axil_rvalid,
  input  logic              s_axil_rready,

  output logic              reg_wr,       // pulse
  output logic [ADDR_W-1:0] reg_waddr,
  output logic [31:0]       reg_wdata,
  output logic              reg_rd,       // pulse; reg_rdata sampled same cycle
  output logic [ADDR_W-1:0] reg_raddr,
  input  logic [31:0]       reg_rdata
);

  localparam logic [1:0] RESP_OKAY   = 2'b00;
  localparam logic [1:0] RESP_SLVERR = 2'b10;

  // Write channel: accept address and data together, then respond.
  wire wr_hs = s_axil_awvalid && s_axil_wvalid && !s_axil_bvalid;
  assign s_axil_awready = wr_hs;
  assign s_axil_wready  = wr_hs;

  assign reg_wr    = wr_hs && (s_axil_wstrb == 4'hF);
  assign reg_waddr = s_axil_awaddr;
  assign reg_wdata = s_axil_wdata;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      s_axil_bvalid <= 1'b0;
      s_axil_bresp  <= RESP_OKAY;
    end else begin
      if (wr_hs) begin
        s_axil_bvalid <= 1'b1;
        s_axil_bresp  <= (s_axil_wstrb == 4'hF) ? RESP_OKAY : RESP_SLVERR;
      end else if (s_axil_bready) begin
        s_axil_bvalid <= 1'b0;
      end
    end
  end

  // Read channel
  wire rd_hs = s_axil_arvalid && !s_axil_rvalid;
  assign s_axil_arready = rd_hs;
  assign reg_rd    = rd_hs;
  assign reg_raddr = s_axil_araddr;

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      s_axil_rvalid <= 1'b0;
      s_axil_rdata  <= '0;
      s_axil_rresp  <= RESP_OKAY;
    end else begin
      if (rd_hs) begin
        s_axil_rvalid <= 1'b1;
        s_axil_rdata  <= reg_rdata;
        s_axil_rresp  <= RESP_OKAY;
      end else if (s_axil_rready) begin
        s_axil_rvalid <= 1'b0;
      end
    end
  end

endmodule
