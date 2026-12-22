// Abstract command-governor decision plumbing. No aircraft control logic.
//
// Mirrors evaluate_request() in src/fscp/governor.py. The policy
// assessment (permitted / constrained / reason) is supplied by a separately
// specified policy model; this block never computes flight envelopes,
// dynamics, actuator values, or control laws.
//
// Fail-closed priority chain (first match wins):
//   1. supervisor unhealthy              -> REJECT    RC_SUPERVISOR_UNHEALTHY
//   2. deadline missed                   -> DEGRADED  RC_DEADLINE_MISSED
//   3. state validity != VALID           -> DEGRADED  RC_STATE_<validity>
//   4. now < state timestamp             -> REJECT    RC_STATE_FUTURE_TS
//   5. now - state timestamp > max age   -> DEGRADED  RC_STATE_STALE_AGE
//   6. policy reason missing/malformed   -> REJECT    RC_MISSING_POLICY_REASON
//   7. policy not permitted              -> REJECT    <policy reason>
//   8. policy constrained                -> CONSTRAIN <policy reason>
//   9. otherwise                         -> ACCEPT    <policy reason>
//
// Policy reason codes must be >= RC_POLICY_BASE so they can never be
// confused with governor-generated codes; anything lower is treated as a
// missing reason (step 6).
//
// Every request produces exactly one decision, one cycle later, carrying
// the request id, the state sequence it was judged against, a reason code
// and the decision time.                    (FSCP-F-002, FSCP-F-003)
// Operator intent enters only as a request id; there is no data path from
// the request to any output other than this decision record.
//                                            (FSCP-SYS-003, FSCP-SYS-009,
//                                             FSCP-F-001, FSCP-F-009)
// Reset value of the decision register is REJECT (FSCP-S-001).
//
// Non-actuating research RTL.
module fscp_command_governor
  import fscp_pkg::*;
(
  input  logic                  clk,
  input  logic                  rst_n,

  input  logic                  req_valid,
  input  logic [REQID_W-1:0]    req_id,

  input  logic [SEQ_W-1:0]      state_seq,
  input  logic [TS_W-1:0]       state_ts_ns,
  input  data_validity_e        state_validity,

  input  logic                  policy_permitted,
  input  logic                  policy_constrained,
  input  logic [REASON_W-1:0]   policy_reason,

  input  logic                  supervisor_healthy,
  input  logic                  deadline_met,

  input  logic [TS_W-1:0]       now_ns,
  input  logic [TS_W-1:0]       max_state_age_ns,

  output logic                  dec_valid,         // pulse
  output logic [REQID_W-1:0]    dec_req_id,
  output logic [SEQ_W-1:0]      dec_state_seq,
  output decision_kind_e        dec_kind,
  output logic [REASON_W-1:0]   dec_reason,
  output logic [TS_W-1:0]       dec_decided_at_ns
);

  decision_kind_e        kind;
  logic [REASON_W-1:0]   reason;

  always_comb begin
    if (!supervisor_healthy) begin
      kind = DK_REJECT;    reason = RC_SUPERVISOR_UNHEALTHY;
    end else if (!deadline_met) begin
      kind = DK_DEGRADED;  reason = RC_DEADLINE_MISSED;
    end else if (state_validity != DV_VALID) begin
      kind = DK_DEGRADED;
      case (state_validity)
        DV_DEGRADED: reason = RC_STATE_DEGRADED;
        DV_STALE:    reason = RC_STATE_STALE_FLAG;
        DV_MISSING:  reason = RC_STATE_MISSING;
        default:     reason = RC_STATE_INVALID;  // includes undefined encodings
      endcase
    end else if (now_ns < state_ts_ns) begin
      kind = DK_REJECT;    reason = RC_STATE_FUTURE_TS;
    end else if (now_ns - state_ts_ns > max_state_age_ns) begin
      kind = DK_DEGRADED;  reason = RC_STATE_STALE_AGE;
    end else if (policy_reason < RC_POLICY_BASE) begin
      kind = DK_REJECT;    reason = RC_MISSING_POLICY_REASON;
    end else if (!policy_permitted) begin
      kind = DK_REJECT;    reason = policy_reason;
    end else if (policy_constrained) begin
      kind = DK_CONSTRAIN; reason = policy_reason;
    end else begin
      kind = DK_ACCEPT;    reason = policy_reason;
    end
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      dec_valid         <= 1'b0;
      dec_req_id        <= '0;
      dec_state_seq     <= '0;
      dec_kind          <= DK_REJECT;
      dec_reason        <= RC_SUPERVISOR_UNHEALTHY;
      dec_decided_at_ns <= '0;
    end else begin
      dec_valid <= req_valid;
      if (req_valid) begin
        dec_req_id        <= req_id;
        dec_state_seq     <= state_seq;
        dec_kind          <= kind;
        dec_reason        <= reason;
        dec_decided_at_ns <= now_ns;
      end
    end
  end

endmodule
