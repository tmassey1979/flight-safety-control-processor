// Bounded per-source ingress FIFO with explicit, latched overflow.
//
// Mirrors BoundedSensorIngress in src/fscp/queued_ingress.py:
//   * fixed capacity, no dynamic growth            (FSCP-RT-004, FSCP-SYS-006)
//   * a push into a full queue is refused, counted, and latched; no stored
//     entry is ever overwritten or evicted        (FSCP-RT-003)
//   * depth, high watermark, accepted and overflow counts are observable
//                                                  (FSCP-RT-003)
//
// Cycle semantics (deterministic, documented for FSCP-RT-001 analysis):
//   * Fullness is judged on the depth at the start of the cycle. A push
//     arriving while full is an overflow even if a pop happens in the same
//     cycle. This is conservative and matches the model, where enqueue and
//     drain are separate operations.
//   * Reads are first-word-fall-through: rd_data is valid when !empty.
//   * The overflow latch clears only on reset. Clearing is a supervisory
//     policy decision and is deliberately not provided here (FSCP-S-003).
//   * Counters saturate rather than wrap.
//
// Non-actuating research RTL.
module fscp_bounded_fifo #(
  parameter int WIDTH = fscp_pkg::SAMPLE_W,
  parameter int DEPTH = 8,          // placeholder capacity, not a requirement
  parameter int CNT_W = fscp_pkg::CNT_W
) (
  input  logic                     clk,
  input  logic                     rst_n,

  input  logic                     wr_en,
  input  logic [WIDTH-1:0]         wr_data,
  output logic                     wr_accepted,   // pulse: entry stored
  output logic                     wr_overflow,   // pulse: entry refused

  input  logic                     rd_en,
  output logic [WIDTH-1:0]         rd_data,
  output logic                     empty,
  output logic                     full,

  output logic [$clog2(DEPTH+1)-1:0] depth,
  output logic [$clog2(DEPTH+1)-1:0] high_watermark,
  output logic [CNT_W-1:0]         accepted_count,
  output logic [CNT_W-1:0]         overflow_count,
  output logic                     overflow_latched
);

  localparam int PTR_W = (DEPTH > 1) ? $clog2(DEPTH) : 1;
  localparam int DEP_W = $clog2(DEPTH+1);

  initial begin
    if (DEPTH < 1) $fatal(1, "fscp_bounded_fifo: DEPTH must be >= 1");
  end

  logic [WIDTH-1:0] mem [DEPTH];
  logic [PTR_W-1:0] wr_ptr, rd_ptr;
  logic [DEP_W-1:0] count;

  wire do_write = wr_en && (count != DEP_W'(DEPTH));
  wire do_read  = rd_en && (count != '0);

  assign empty       = (count == '0);
  assign full        = (count == DEP_W'(DEPTH));
  assign depth       = count;
  assign rd_data     = mem[rd_ptr];
  assign wr_accepted = do_write;
  assign wr_overflow = wr_en && !do_write;

  function automatic logic [PTR_W-1:0] next_ptr(input logic [PTR_W-1:0] p);
    return (p == PTR_W'(DEPTH-1)) ? '0 : p + 1'b1;
  endfunction

  function automatic logic [CNT_W-1:0] sat_inc(input logic [CNT_W-1:0] v);
    return (&v) ? v : v + 1'b1;
  endfunction

  always_ff @(posedge clk) begin
    if (do_write) mem[wr_ptr] <= wr_data;
  end

  logic [DEP_W-1:0] count_next;
  always_comb begin
    count_next = count;
    case ({do_write, do_read})
      2'b10:   count_next = count + 1'b1;
      2'b01:   count_next = count - 1'b1;
      default: count_next = count;
    endcase
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      wr_ptr           <= '0;
      rd_ptr           <= '0;
      count            <= '0;
      high_watermark   <= '0;
      accepted_count   <= '0;
      overflow_count   <= '0;
      overflow_latched <= 1'b0;
    end else begin
      if (do_write) begin
        wr_ptr         <= next_ptr(wr_ptr);
        accepted_count <= sat_inc(accepted_count);
      end
      if (do_read) rd_ptr <= next_ptr(rd_ptr);
      if (wr_overflow) begin
        overflow_count   <= sat_inc(overflow_count);
        overflow_latched <= 1'b1;
      end
      count <= count_next;
      if (count_next > high_watermark) high_watermark <= count_next;
    end
  end

endmodule
