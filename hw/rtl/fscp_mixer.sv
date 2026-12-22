// PL motor mixer for up to 8 motors (ADR 0010; FSCP-F-011, F-012, S-008, S-011).
// Subscale, uncrewed prototype only (ADR 0011, FSCP-S-012).
//
// Allocates [thrust, roll, pitch, yaw] to per-motor thrust with attitude priority:
// stage 0 full wrench; stage 1 drops yaw; stages 2/3 halve and quarter roll/pitch;
// stage 4 thrust only (always feasible). Stages 1-4 use the yaw-free table (pf, inv_uf):
// yaw torque floats so roll/pitch can be kept (hex-X with one motor out gives up heading). In each stage the collective c is the
// requested thrust clamped to the interval that keeps every active motor inside
// [0, t_max]. Bit-exact with src/fscp/flight/fixed_mixer.py.
//
// Fail closed: an unknown layout code, a motor count that does not match it, or a
// failure mask with no table gives all-zero outputs with layout_valid = 0.
// One motor per cycle: about 2 * 8 cycles per stage, under 100 cycles worst case.
module fscp_mixer
  import fscp_flight_pkg::*;
(
  input  logic                     clk,
  input  logic                     rst_n,
  input  logic                     start,
  input  logic signed [31:0]       thrust,      // Q16.16 N
  input  logic signed [31:0]       tau_l,       // Q16.16 N m
  input  logic signed [31:0]       tau_m,
  input  logic signed [31:0]       tau_n,
  input  logic signed [31:0]       t_max,       // Q16.16 N, per motor, > 0
  input  logic [2:0]               layout_code, // 1 quad-X, 2 hex-X, 3 octo-X, 4 coax-X8
  input  logic [3:0]               motor_count,
  input  logic [N_SLOTS-1:0]       failed_mask,
  output logic                     done,        // one-cycle pulse; outputs valid from then on
  output logic signed [N_SLOTS-1:0][31:0] motor, // Q16.16 N, each in [0, t_max]
  output logic                     saturated,
  output logic                     layout_valid,
  output logic                     reconfig_ok
);
  typedef enum logic [2:0] {S_IDLE, S_PASS1, S_CHECK, S_PASS2, S_DONE} state_e;
  state_e state;

  /* verilator lint_off UNUSEDSIGNAL */  // tbl.valid/active are consumed at load time
  mix_entry_t                 tbl;
  /* verilator lint_on UNUSEDSIGNAL */
  logic [N_SLOTS-1:0]         act;
  logic signed [31:0]         thr_c, tl_c, tm_c, tn_c, tmax_r;
  logic                       clamped;
  logic [2:0]                 stage;
  logic [2:0]                 idx;
  logic signed [N_SLOTS-1:0][47:0] a;
  logic signed [47:0]         lo, hi, c;
  logic                       any, infeas;

  // ---------------------------------------------------------------- selection
  function automatic logic [3:0] layout_n(input logic [2:0] code);
    case (code)
      3'd1: return 4'd4;
      3'd2: return 4'd6;
      3'd3, 3'd4: return 4'd8;
      default: return 4'd0;
    endcase
  endfunction

  logic [3:0] fail_idx;
  logic       one_fail, multi_fail, code_ok, mask_ok;
  always_comb begin
    fail_idx = 4'd0;
    for (int i = N_SLOTS - 1; i >= 0; i--) if (failed_mask[i]) fail_idx = 4'(i);
    one_fail   = (failed_mask != '0) && ((failed_mask & (failed_mask - 1'b1)) == '0);
    multi_fail = (failed_mask != '0) && !one_fail;
    code_ok    = (layout_n(layout_code) != 4'd0) && (layout_n(layout_code) == motor_count);
    mask_ok    = (motor_count == 4'd8) || ((failed_mask >> motor_count) == '0);
  end

  // ---------------------------------------------------------------- datapath
  function automatic logic signed [31:0] clamp32(input logic signed [47:0] x,
                                                  input logic signed [47:0] l, input logic signed [47:0] h);
    if (x < l) return 32'(l);
    if (x > h) return 32'(h);
    return 32'(x);
  endfunction

  logic yaw_en, att_en;
  logic [1:0] att_sh;
  always_comb begin
    yaw_en = (stage == 3'd0);
    att_en = (stage != 3'd4);
    att_sh = (stage == 3'd2) ? 2'd1 : (stage == 3'd3) ? 2'd2 : 2'd0;
  end

  logic signed [95:0] acc;
  logic signed [47:0] a_i, lo_i, hi_i;
  logic signed [95:0] lo_p, hi_p, cu_p;
  logic signed [31:0] p_u, p_l, p_m, inv_i;
  always_comb begin
    p_u   = yaw_en ? tbl.p[idx][0] : tbl.pf[idx][0];
    p_l   = yaw_en ? tbl.p[idx][1] : tbl.pf[idx][1];
    p_m   = yaw_en ? tbl.p[idx][2] : tbl.pf[idx][2];
    inv_i = yaw_en ? tbl.inv_u[idx] : tbl.inv_uf[idx];
    acc  = 96'(p_l) * 96'(tl_c) + 96'(p_m) * 96'(tm_c)
         + (yaw_en ? 96'(tbl.p[idx][3]) * 96'(tn_c) : 96'sd0);
    a_i  = att_en ? 48'(acc >>> (P_FRAC + 32'(att_sh))) : 48'sd0;
    lo_p = -(96'(a_i)) * 96'(inv_i);
    hi_p = (96'(tmax_r) - 96'(a_i)) * 96'(inv_i);
    // 1/u < 0 swaps the interval ends; 1/u = 0 means the motor has no collective share.
    lo_i = (inv_i < 0) ? 48'(hi_p >>> P_FRAC) : 48'(lo_p >>> P_FRAC);
    hi_i = (inv_i < 0) ? 48'(lo_p >>> P_FRAC) : 48'(hi_p >>> P_FRAC);
    cu_p = 96'(c) * 96'(p_u);
  end

  // ---------------------------------------------------------------- control
  logic [3:0] n_act;
  always_comb begin
    n_act = '0;
    for (int i = 0; i < N_SLOTS; i++) n_act += 4'(act[i]);
  end

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      state <= S_IDLE; done <= 1'b0; motor <= '0; saturated <= 1'b0;
      layout_valid <= 1'b0; reconfig_ok <= 1'b0; stage <= '0; idx <= '0;
      tbl <= '0; act <= '0; a <= '0; lo <= '0; hi <= '0; c <= '0; any <= 1'b0; infeas <= 1'b0;
      thr_c <= '0; tl_c <= '0; tm_c <= '0; tn_c <= '0; tmax_r <= '0; clamped <= 1'b0;
    end else begin
      done <= 1'b0;
      case (state)
        S_IDLE: if (start) begin
          tmax_r <= t_max;
          tl_c <= clamp32(48'(tau_l), -48'(TAU_MAX), 48'(TAU_MAX));
          tm_c <= clamp32(48'(tau_m), -48'(TAU_MAX), 48'(TAU_MAX));
          tn_c <= clamp32(48'(tau_n), -48'(TAU_MAX), 48'(TAU_MAX));
          clamped <= (tau_l > TAU_MAX) || (tau_l < -TAU_MAX) || (tau_m > TAU_MAX) || (tau_m < -TAU_MAX)
                  || (tau_n > TAU_MAX) || (tau_n < -TAU_MAX);
          stage <= '0; idx <= '0;
          if (!code_ok || !mask_ok || multi_fail) begin
            tbl <= '0; act <= '0; layout_valid <= 1'b0; reconfig_ok <= 1'b0;
            motor <= '0; saturated <= 1'b0; state <= S_DONE;
          end else begin
            mix_entry_t e;
            e = mixer_rom(6'(layout_code) * 6'd9 + (one_fail ? 6'(fail_idx) + 6'd1 : 6'd0));
            layout_valid <= 1'b1;
            if (e.valid) begin
              tbl <= e; act <= e.active; reconfig_ok <= 1'b1;
            end else begin  // failure the layout cannot absorb: best effort on the base table
              e = mixer_rom(6'(layout_code) * 6'd9);
              tbl <= e; act <= e.active & ~failed_mask; reconfig_ok <= 1'b0;
            end
            thr_c <= thrust;  // clamped to [0, n_act * t_max] once act is known (S_PASS1 entry)
            state <= S_PASS1; any <= 1'b0; infeas <= 1'b0;
          end
        end
        S_PASS1: begin
          if (stage == 3'd0 && idx == 3'd0) begin
            logic signed [47:0] tl;
            tl = 48'(n_act) * 48'(tmax_r);
            if (48'(thr_c) < 0) begin thr_c <= 32'sd0; clamped <= 1'b1; end
            else if (48'(thr_c) > tl) begin thr_c <= 32'(tl); clamped <= 1'b1; end
          end
          if (act[idx]) begin
            a[idx] <= a_i;
            if (inv_i == 32'sd0) begin
              if (a_i < 0 || a_i > 48'(tmax_r)) infeas <= 1'b1;
            end else begin
              if (!any || lo_i > lo) lo <= lo_i;
              if (!any || hi_i < hi) hi <= hi_i;
              any <= 1'b1;
            end
          end else a[idx] <= '0;
          idx <= idx + 3'd1;
          if (idx == 3'(N_SLOTS - 1)) state <= S_CHECK;
        end
        S_CHECK: begin
          if (!any) begin
            motor <= '0; saturated <= 1'b0; state <= S_DONE;
          end else if (!infeas && lo <= hi) begin
            logic signed [47:0] cc;
            cc = (48'(thr_c) < lo) ? lo : (48'(thr_c) > hi) ? hi : 48'(thr_c);
            c <= cc;
            saturated <= clamped || (stage != 3'd0) || (cc != 48'(thr_c));
            idx <= '0; state <= S_PASS2;
          end else begin
            stage <= stage + 3'd1; idx <= '0; any <= 1'b0; infeas <= 1'b0; state <= S_PASS1;
          end
        end
        S_PASS2: begin
          motor[idx] <= act[idx] ? clamp32(a[idx] + 48'(cu_p >>> P_FRAC), 48'sd0, 48'(tmax_r)) : 32'sd0;
          idx <= idx + 3'd1;
          if (idx == 3'(N_SLOTS - 1)) state <= S_DONE;
        end
        S_DONE: begin done <= 1'b1; state <= S_IDLE; end
        default: state <= S_IDLE;
      endcase
    end
  end

`ifndef SYNTHESIS
  // Safety properties (FSCP-S-008, F-011).
  always_ff @(posedge clk) if (rst_n && done) begin
    for (int i = 0; i < N_SLOTS; i++) begin
      assert (motor[i] >= 0 && motor[i] <= tmax_r) else $error("motor %0d out of [0, t_max]", i);
      assert (act[i] || motor[i] == 0) else $error("inactive slot %0d driven", i);
    end
    assert (layout_valid || motor == '0) else $error("outputs nonzero with invalid layout");
  end
`endif
endmodule
