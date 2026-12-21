// Safety-supervision monitor: windowed heartbeat + per-request deadline.
//
// Observes a monitored partition (e.g. the governor path or an R5F
// service) and reports health to the governor. It does not take any
// corrective action itself; fault response is defined per fault class by
// the consumer (FSCP-S-003).
//
// Heartbeat (windowed watchdog):
//   * after the first kick, each kick must arrive no sooner than
//     hb_min_cycles and no later than hb_max_cycles after the previous one
//   * too early  -> FAULT_HB_EARLY, too late -> FAULT_HB_LATE
// Deadline:
//   * a job_start pulse opens a window of deadline_cycles; job_done must
//     arrive within it, else FAULT_DEADLINE. job_start while a job is
//     still open is FAULT_OVERLAP.
//
// Health semantics (FSCP-S-001: unknown is never healthy):
//   * out of reset supervisor_healthy is LOW until the first in-window
//     kick is observed
//   * any heartbeat fault latches supervisor_healthy LOW until reset
//   * deadline_met drops on a deadline/overlap fault and stays low until
//     reset; deadline_miss_count keeps counting (FSCP-RT-003)
//   * fault_flags are sticky per class, for diagnosis
//
// Independence limitation (FSCP-S-002, FSCP-S-007, FSCP-S-004): on the
// K26 prototype this block shares the PL clock, reset, power and silicon
// with what it monitors. It can detect a stalled or runaway partition but
// is NOT an independent supervisor; common-cause faults (clock loss,
// power, configuration upset) are outside its coverage and must be
// handled by a separately justified mechanism.
//
// Window/budget values are runtime inputs; no numeric timing target is
// allocated by the requirements (FSCP-RT-001).
// Non-actuating research RTL.
module fscp_supervisor
  import fscp_pkg::*;
#(
  parameter int CYC_W = 32
) (
  input  logic              clk,
  input  logic              rst_n,

  input  logic [CYC_W-1:0]  hb_min_cycles,
  input  logic [CYC_W-1:0]  hb_max_cycles,
  input  logic              hb_kick,

  input  logic [CYC_W-1:0]  deadline_cycles,
  input  logic              job_start,
  input  logic              job_done,

  output logic              supervisor_healthy,
  output logic              deadline_met,
  output logic [3:0]        fault_flags,          // sticky, see FAULT_* bits
  output logic [CNT_W-1:0]  deadline_miss_count,
  output logic [CYC_W-1:0]  worst_job_cycles      // observed worst case (FSCP-RT-002)
);

  localparam int FAULT_HB_EARLY = 0;
  localparam int FAULT_HB_LATE  = 1;
  localparam int FAULT_DEADLINE = 2;
  localparam int FAULT_OVERLAP  = 3;

  logic [CYC_W-1:0] hb_cnt, job_cnt;
  logic             hb_seen, job_open;

  // The window is armed by the first kick after reset. Before that the
  // monitored partition is "unknown": reported unhealthy, but not latched
  // as a fault, so software can configure the window and start kicking.
  wire hb_early = hb_seen && hb_kick && (hb_cnt < hb_min_cycles);
  wire hb_late  = hb_seen && !hb_kick && (hb_cnt >= hb_max_cycles);
  wire overlap  = job_start && job_open && !job_done;
  wire job_miss = job_open && !job_done && (job_cnt >= deadline_cycles);

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      hb_cnt              <= '0;
      hb_seen             <= 1'b0;
      job_cnt             <= '0;
      job_open            <= 1'b0;
      supervisor_healthy  <= 1'b0;
      deadline_met        <= 1'b1;
      fault_flags         <= '0;
      deadline_miss_count <= '0;
      worst_job_cycles    <= '0;
    end else begin
      // Heartbeat window
      if (hb_kick) hb_cnt <= '0;
      else if (!(&hb_cnt)) hb_cnt <= hb_cnt + 1'b1;

      if (hb_early) fault_flags[FAULT_HB_EARLY] <= 1'b1;
      if (hb_late)  fault_flags[FAULT_HB_LATE]  <= 1'b1;

      if (hb_kick) hb_seen <= 1'b1;
      supervisor_healthy <= (hb_seen || hb_kick) &&
                            !hb_early && !hb_late &&
                            !fault_flags[FAULT_HB_EARLY] && !fault_flags[FAULT_HB_LATE];

      // Deadline window
      if (job_open && job_done) begin
        job_open <= 1'b0;
        if (job_cnt > worst_job_cycles) worst_job_cycles <= job_cnt;
      end
      if (job_miss) begin
        job_open     <= 1'b0;
        fault_flags[FAULT_DEADLINE] <= 1'b1;
        deadline_met <= 1'b0;
        if (!(&deadline_miss_count)) deadline_miss_count <= deadline_miss_count + 1'b1;
      end
      if (overlap) begin
        fault_flags[FAULT_OVERLAP] <= 1'b1;
        deadline_met <= 1'b0;
      end
      if (job_start && !(job_open && !job_done && !job_miss) ) begin
        job_open <= 1'b1;
        job_cnt  <= '0;
      end else if (job_open && !job_done && !job_miss) begin
        job_cnt <= job_cnt + 1'b1;
      end
    end
  end

endmodule
