// Fixed-point types and constants for the PL flight controller (ADR 0010).
// Forces/torques: signed Q16.16. Mixer coefficients: signed Q8.24.
// Bit-exact Python twin: src/fscp/flight/fixed_mixer.py.
package fscp_flight_pkg;
  localparam int F_FRAC  = 16;
  localparam int P_FRAC  = 24;
  localparam int N_SLOTS = 8;
  localparam logic signed [31:0] TAU_MAX = 32'sd256 <<< F_FRAC;  // 256 N m

  typedef struct packed {
    logic                                valid;
    logic [N_SLOTS-1:0]                  active;
    logic signed [N_SLOTS-1:0][3:0][31:0] p;      // [slot][thrust, roll, pitch, yaw]
    logic signed [N_SLOTS-1:0][31:0]     inv_u;
    logic signed [N_SLOTS-1:0][2:0][31:0] pf;     // yaw-free: [slot][thrust, roll, pitch]
    logic signed [N_SLOTS-1:0][31:0]     inv_uf;
  } mix_entry_t;

`include "fscp_mixer_tables.svh"
endpackage
