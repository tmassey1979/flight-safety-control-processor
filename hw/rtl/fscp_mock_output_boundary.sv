// Mock protected output-authority boundary. RECORD-ONLY.
//
// Mirrors MockOutputBoundary in src/fscp/mock_boundary.py and extends it
// to cover every rejection class named by FSCP-F-006. It has NO physical
// outputs: accepted decisions are written into a bounded record buffer
// that diagnostic software may read. There are no actuator, PWM, motor,
// ESC, or I/O-pin ports and none may be added in this project phase.
//                                            (FSCP-S-005, FSCP-SYS-003)
//
// Checks, first match wins:
//   1. issuer tag != AUTH_TAG                -> MB_UNAUTHORIZED
//   2. reason code == 0                      -> MB_MALFORMED
//   3. decided_at in the future, or older
//      than max_decision_age_ns              -> MB_STALE
//   4. kind not ACCEPT / CONSTRAIN           -> MB_NOT_PERMITTED
//   5. record buffer full                    -> MB_FULL (explicit, no overwrite)
//   otherwise                                -> MB_RECORDED
//
// The issuer tag models a hardware-enforced authorization path: only the
// governor's decision port is wired with AUTH_TAG at integration. It is an
// architectural marker for negative-path testing, not a security
// mechanism.
//
// Traceability: FSCP-F-006, FSCP-F-001, FSCP-SYS-003, FSCP-S-005,
//               FSCP-RT-003, FSCP-RT-004
// Non-actuating research RTL.
module fscp_mock_output_boundary
  import fscp_pkg::*;
#(
  parameter logic [3:0] AUTH_TAG = 4'hA,
  parameter int         DEPTH    = 16     // placeholder record capacity
) (
  input  logic                  clk,
  input  logic                  rst_n,

  input  logic                  in_valid,
  input  logic [3:0]            in_issuer_tag,
  input  logic [REQID_W-1:0]    in_req_id,
  input  logic [SEQ_W-1:0]      in_state_seq,
  input  decision_kind_e        in_kind,
  input  logic [REASON_W-1:0]   in_reason,
  input  logic [TS_W-1:0]       in_decided_at_ns,

  input  logic [TS_W-1:0]       now_ns,
  input  logic [TS_W-1:0]       max_decision_age_ns,

  output logic                  result_valid,      // pulse
  output boundary_status_e      result,

  // Diagnostic read-back of recorded decisions (FWFT).
  input  logic                  rec_rd_en,
  output logic                  rec_empty,
  output logic [REQID_W-1:0]    rec_req_id,
  output logic [SEQ_W-1:0]      rec_state_seq,
  output decision_kind_e        rec_kind,
  output logic [REASON_W-1:0]   rec_reason,

  output logic [CNT_W-1:0]      recorded_count,
  output logic [CNT_W-1:0]      rejected_count
);

  localparam int REC_W = REQID_W + SEQ_W + 2 + REASON_W;

  boundary_status_e verdict;
  logic             fifo_full;

  always_comb begin
    if (in_issuer_tag != AUTH_TAG)                     verdict = MB_UNAUTHORIZED;
    else if (in_reason == '0)                          verdict = MB_MALFORMED;
    else if (in_decided_at_ns > now_ns ||
             now_ns - in_decided_at_ns > max_decision_age_ns)
                                                       verdict = MB_STALE;
    else if (in_kind != DK_ACCEPT && in_kind != DK_CONSTRAIN)
                                                       verdict = MB_NOT_PERMITTED;
    else if (fifo_full)                                verdict = MB_FULL;
    else                                               verdict = MB_RECORDED;
  end

  wire do_record = in_valid && (verdict == MB_RECORDED);
  logic [REC_W-1:0] rec_data;
  logic [1:0]       rec_kind_raw;

  /* verilator lint_off PINCONNECTEMPTY */
  fscp_bounded_fifo #(.WIDTH(REC_W), .DEPTH(DEPTH)) u_records (
    .clk, .rst_n,
    .wr_en(do_record),
    .wr_data({in_req_id, in_state_seq, 2'(in_kind), in_reason}),
    .wr_accepted(), .wr_overflow(),
    .rd_en(rec_rd_en), .rd_data(rec_data),
    .empty(rec_empty), .full(fifo_full),
    .depth(), .high_watermark(), .accepted_count(), .overflow_count(),
    .overflow_latched()
  );
  /* verilator lint_on PINCONNECTEMPTY */

  assign {rec_req_id, rec_state_seq, rec_kind_raw, rec_reason} = rec_data;
  assign rec_kind = decision_kind_e'(rec_kind_raw);

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      result_valid   <= 1'b0;
      result         <= MB_NOT_PERMITTED;
      recorded_count <= '0;
      rejected_count <= '0;
    end else begin
      result_valid <= in_valid;
      if (in_valid) begin
        result <= verdict;
        if (verdict == MB_RECORDED) begin
          if (!(&recorded_count)) recorded_count <= recorded_count + 1'b1;
        end else begin
          if (!(&rejected_count)) rejected_count <= rejected_count + 1'b1;
        end
      end
    end
  end

endmodule
