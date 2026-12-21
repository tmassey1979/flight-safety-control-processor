// Per-source sample metadata validator.
//
// Mirrors SensorFabric.ingest() in src/fscp/sensor_fabric.py. Checks are
// applied in the same priority order as the model:
//   1. unknown source                        -> SS_UNKNOWN_SOURCE
//   2. integrity flag / digest / version < 1 -> SS_INTEGRITY_FAILURE
//   3. timestamp later than now              -> SS_FUTURE_TIMESTAMP
//   4. same sequence as latest accepted      -> SS_DUPLICATE_SEQUENCE
//   5. lower sequence than latest accepted   -> SS_OUT_OF_ORDER
//   6. timestamp lower than latest accepted  -> SS_TIMESTAMP_REGRESSION
//   otherwise accept; a forward sequence gap sets gap_pending and adds the
//   gap to a saturating missing-sequence count; a contiguous sample clears
//   gap_pending.
//
// Only accepted samples update per-source state. Rejected samples are
// reported with an explicit status, never dropped silently.
//
// Traceability: FSCP-SYS-001, FSCP-F-004, FSCP-S-001, FSCP-RT-003
//
// Timing: one sample per cycle, status registered one cycle after in_valid.
// Non-actuating research RTL.
module fscp_sample_validator
  import fscp_pkg::*;
#(
  parameter int NUM_SRC = 4
) (
  input  logic                   clk,
  input  logic                   rst_n,

  input  logic                   in_valid,
  input  sample_t                in_sample,
  input  logic [TS_W-1:0]        now_ns,

  output logic                   status_valid,
  output sample_status_e         status,
  output logic [SRC_W-1:0]       status_source,

  // Latest accepted state per source, for the snapshot assembler.
  output logic [NUM_SRC-1:0]     has_sample,
  output logic [SEQ_W-1:0]       latest_seq     [NUM_SRC],
  output logic [TS_W-1:0]        latest_ts      [NUM_SRC],
  output logic [NUM_SRC-1:0]     gap_pending,
  output logic [CNT_W-1:0]       missing_count  [NUM_SRC]
);

  initial begin
    if (NUM_SRC < 1 || NUM_SRC > (1 << SRC_W))
      $fatal(1, "fscp_sample_validator: NUM_SRC out of range for SRC_W");
  end

  localparam int IDX_W = (NUM_SRC > 1) ? $clog2(NUM_SRC) : 1;

  wire known = (32'(in_sample.source_id) < NUM_SRC);
  wire [IDX_W-1:0] idx = known ? in_sample.source_id[IDX_W-1:0] : '0;

  wire [SEQ_W-1:0] prev_seq = latest_seq[idx];
  wire [TS_W-1:0]  prev_ts  = latest_ts[idx];
  wire             prev_ok  = has_sample[idx];
  wire [SEQ_W-1:0] gap      = in_sample.seq_num - prev_seq - 1'b1;

  sample_status_e verdict;
  always_comb begin
    if (!known)
      verdict = SS_UNKNOWN_SOURCE;
    else if (!in_sample.integrity_ok || !in_sample.digest_present ||
             in_sample.payload_version == '0)
      verdict = SS_INTEGRITY_FAILURE;
    else if (in_sample.timestamp_ns > now_ns)
      verdict = SS_FUTURE_TIMESTAMP;
    else if (prev_ok && in_sample.seq_num == prev_seq)
      verdict = SS_DUPLICATE_SEQUENCE;
    else if (prev_ok && in_sample.seq_num < prev_seq)
      verdict = SS_OUT_OF_ORDER;
    else if (prev_ok && in_sample.timestamp_ns < prev_ts)
      verdict = SS_TIMESTAMP_REGRESSION;
    else
      verdict = SS_ACCEPTED;
  end

  function automatic logic [CNT_W-1:0] sat_add(input logic [CNT_W-1:0] a,
                                               input logic [SEQ_W-1:0] b);
    logic [CNT_W:0] s;
    s = {1'b0, a} + (CNT_W+1)'(b);
    return s[CNT_W] ? '1 : s[CNT_W-1:0];
  endfunction

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      status_valid  <= 1'b0;
      status        <= SS_UNKNOWN_SOURCE;
      status_source <= '0;
      has_sample    <= '0;
      gap_pending   <= '0;
      for (int i = 0; i < NUM_SRC; i++) begin
        latest_seq[i]    <= '0;
        latest_ts[i]     <= '0;
        missing_count[i] <= '0;
      end
    end else begin
      status_valid <= in_valid;
      if (in_valid) begin
        status        <= verdict;
        status_source <= in_sample.source_id;
        if (verdict == SS_ACCEPTED) begin
          if (prev_ok) begin
            if (gap != '0) begin
              gap_pending[idx]   <= 1'b1;
              missing_count[idx] <= sat_add(missing_count[idx], gap);
            end else begin
              gap_pending[idx]   <= 1'b0;
            end
          end
          has_sample[idx] <= 1'b1;
          latest_seq[idx] <= in_sample.seq_num;
          latest_ts[idx]  <= in_sample.timestamp_ns;
        end
      end
    end
  end

endmodule
