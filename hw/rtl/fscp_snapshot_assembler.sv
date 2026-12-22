// Coherent snapshot assembler.
//
// Mirrors SensorFabric.snapshot() and BoundedSensorIngress.snapshot() in
// src/fscp/sensor_fabric.py and src/fscp/queued_ingress.py:
//   * per-source validity: MISSING (no accepted sample), INVALID (future
//     timestamp at snapshot time), STALE (age > max_age), else VALID with
//     reason FRESH or SEQUENCE_GAP
//   * skew = max - min timestamp over VALID sources, only when >= 2
//   * fabric validity: INVALID if any source invalid; else DEGRADED if any
//     source not valid, any gap pending, or skew > max_skew (VALID sources
//     then report SNAPSHOT_SKEW); else VALID
//   * ingress validity additionally degrades on any latched queue overflow
//
// Unknown/reset state never reads as healthy: before the first snapshot,
// snap_valid is low and the validity registers hold FV_INVALID (FSCP-S-001).
//
// Traceability: FSCP-SYS-002, FSCP-F-004, FSCP-S-001, FSCP-RT-003
//
// Timing: snapshot is captured on the cycle after snap_req. The min/max
// reduction is a single combinational stage across NUM_SRC sources; for
// large NUM_SRC this must be pipelined (record measured timing per
// FSCP-RT-005 before relying on it).
// Non-actuating research RTL.
module fscp_snapshot_assembler
  import fscp_pkg::*;
#(
  parameter int NUM_SRC = 4
) (
  input  logic                 clk,
  input  logic                 rst_n,

  input  logic                 snap_req,
  input  logic [TS_W-1:0]      now_ns,
  input  logic [TS_W-1:0]      max_age_ns    [NUM_SRC],
  input  logic [TS_W-1:0]      max_skew_ns,

  input  logic [NUM_SRC-1:0]   has_sample,
  input  logic [SEQ_W-1:0]     latest_seq    [NUM_SRC],
  input  logic [TS_W-1:0]      latest_ts     [NUM_SRC],
  input  logic [NUM_SRC-1:0]   gap_pending,
  input  logic [NUM_SRC-1:0]   overflow_latched,

  output logic                 snap_valid,          // pulse
  output logic [TS_W-1:0]      snap_created_at_ns,
  output fabric_validity_e     fabric_validity,
  output fabric_validity_e     ingress_validity,
  output source_validity_e     src_validity  [NUM_SRC],
  output obs_reason_e          src_reason    [NUM_SRC],
  output logic [TS_W-1:0]      src_age_ns    [NUM_SRC],
  output logic [SEQ_W-1:0]     src_seq       [NUM_SRC],
  output logic                 skew_present,
  output logic [TS_W-1:0]      skew_ns
);

  source_validity_e v   [NUM_SRC];
  obs_reason_e      r   [NUM_SRC];
  logic [TS_W-1:0]  age [NUM_SRC];
  logic [TS_W-1:0]  ts_min, ts_max, skew;
  int               n_valid;
  logic             any_invalid, any_not_valid, any_gap, skew_bad;
  fabric_validity_e fv, iv;

  always_comb begin
    ts_min = '1; ts_max = '0; n_valid = 0;
    any_invalid = 1'b0; any_not_valid = 1'b0;
    for (int i = 0; i < NUM_SRC; i++) begin
      age[i] = now_ns - latest_ts[i];
      if (!has_sample[i]) begin
        v[i] = SV_MISSING; r[i] = OR_NO_ACCEPTED_SAMPLE; age[i] = '0;
      end else if (latest_ts[i] > now_ns) begin
        v[i] = SV_INVALID; r[i] = OR_FUTURE_TIMESTAMP;
      end else if (age[i] > max_age_ns[i]) begin
        v[i] = SV_STALE;   r[i] = OR_SAMPLE_TOO_OLD;
      end else begin
        v[i] = SV_VALID;
        r[i] = gap_pending[i] ? OR_SEQUENCE_GAP : OR_FRESH;
        n_valid++;
        if (latest_ts[i] < ts_min) ts_min = latest_ts[i];
        if (latest_ts[i] > ts_max) ts_max = latest_ts[i];
      end
      if (v[i] == SV_INVALID) any_invalid = 1'b1;
      if (v[i] != SV_VALID)   any_not_valid = 1'b1;
    end
    any_gap  = |(gap_pending & has_sample);
    skew     = (n_valid >= 2) ? (ts_max - ts_min) : '0;
    skew_bad = (n_valid >= 2) && (skew > max_skew_ns);

    if (any_invalid)                       fv = FV_INVALID;
    else if (any_not_valid || any_gap)     fv = FV_DEGRADED;
    else if (skew_bad) begin
      fv = FV_DEGRADED;
      for (int i = 0; i < NUM_SRC; i++)
        if (v[i] == SV_VALID) r[i] = OR_SNAPSHOT_SKEW;
    end
    else                                   fv = FV_VALID;

    iv = fv;
    if ((|overflow_latched) && fv != FV_INVALID) iv = FV_DEGRADED;
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      snap_valid         <= 1'b0;
      snap_created_at_ns <= '0;
      fabric_validity    <= FV_INVALID;
      ingress_validity   <= FV_INVALID;
      skew_present       <= 1'b0;
      skew_ns            <= '0;
      for (int i = 0; i < NUM_SRC; i++) begin
        src_validity[i] <= SV_MISSING;
        src_reason[i]   <= OR_NO_ACCEPTED_SAMPLE;
        src_age_ns[i]   <= '0;
        src_seq[i]      <= '0;
      end
    end else begin
      snap_valid <= snap_req;
      if (snap_req) begin
        snap_created_at_ns <= now_ns;
        fabric_validity    <= fv;
        ingress_validity   <= iv;
        skew_present       <= (n_valid >= 2);
        skew_ns            <= skew;
        for (int i = 0; i < NUM_SRC; i++) begin
          src_validity[i] <= v[i];
          src_reason[i]   <= r[i];
          src_age_ns[i]   <= age[i];
          src_seq[i]      <= latest_seq[i];
        end
      end
    end
  end

endmodule
