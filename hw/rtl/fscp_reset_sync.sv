// Reset synchronizer for the K26 programmable logic.
//
// The PS supplies pl_resetn0 asynchronously to pl_clk0. Assertion is
// passed through immediately (asynchronous assert) so the fabric enters
// reset even without a running clock; deassertion is synchronized through
// STAGES flip-flops so every downstream synchronous-reset register leaves
// reset on the same clock edge. All other FSCP blocks use synchronous
// active-low reset, as AMD recommends for UltraScale+ fabric.
//
// Traceability: FSCP-S-001 (no undefined state out of reset),
//               FSCP-PROT-001 (K26-specific mapping)
module fscp_reset_sync #(
  parameter int STAGES = 3
) (
  input  logic clk,
  input  logic arst_n,   // e.g. PS pl_resetn0
  output logic rst_n     // synchronous, active low
);
  (* ASYNC_REG = "TRUE" *) logic [STAGES-1:0] sync_q;

  always_ff @(posedge clk or negedge arst_n) begin
    if (!arst_n) sync_q <= '0;
    else         sync_q <= {sync_q[STAGES-2:0], 1'b1};
  end

  assign rst_n = sync_q[STAGES-1];
endmodule
