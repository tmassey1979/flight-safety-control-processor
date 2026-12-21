// FSCP shared RTL types.
//
// Research/prototype RTL only. Non-actuating: nothing in hw/ drives a
// physical output. Encodings mirror the offline Python contracts in
// src/fscp/contracts.py and src/fscp/sensor_fabric.py so that golden
// vectors can be compared across models.
//
// Traceability: FSCP-SYS-001, FSCP-SYS-002, FSCP-F-002, FSCP-F-003, FSCP-F-004
//
// Widths below are PLACEHOLDERS for prototype experiments. No numeric
// width, rate, or timing target is allocated by the requirements
// (see "Not yet allocated" in docs/requirements/initial-requirements.md).
package fscp_pkg;

  // --- Placeholder widths (prototype parameters, not requirements) -------
  localparam int TS_W     = 64;  // timestamp, nanoseconds
  localparam int SEQ_W    = 32;  // per-source sequence number
  localparam int SRC_W    = 4;   // source identifier
  localparam int VER_W    = 8;   // payload version
  localparam int REQID_W  = 16;  // intent request identifier
  localparam int REASON_W = 8;   // reason code
  localparam int CNT_W    = 32;  // event counters (saturating)

  // --- Sensor sample metadata (payload digest represented by a flag) ----
  typedef struct packed {
    logic [SRC_W-1:0] source_id;
    logic [SEQ_W-1:0] seq_num;
    logic [TS_W-1:0]  timestamp_ns;
    logic [VER_W-1:0] payload_version;
    logic             digest_present;
    logic             integrity_ok;
  } sample_t;

  localparam int SAMPLE_W = $bits(sample_t);

  // --- Per-sample validation outcome (sensor_fabric.SampleStatus) -------
  typedef enum logic [2:0] {
    SS_ACCEPTED             = 3'd0,
    SS_UNKNOWN_SOURCE       = 3'd1,
    SS_INTEGRITY_FAILURE    = 3'd2,
    SS_FUTURE_TIMESTAMP     = 3'd3,
    SS_DUPLICATE_SEQUENCE   = 3'd4,
    SS_OUT_OF_ORDER         = 3'd5,
    SS_TIMESTAMP_REGRESSION = 3'd6
  } sample_status_e;

  // --- Per-source validity (sensor_fabric.SourceValidity) ---------------
  typedef enum logic [1:0] {
    SV_VALID   = 2'd0,
    SV_MISSING = 2'd1,
    SV_STALE   = 2'd2,
    SV_INVALID = 2'd3
  } source_validity_e;

  // --- Per-source observation reason (SourceObservation.reason) ---------
  typedef enum logic [2:0] {
    OR_NO_ACCEPTED_SAMPLE = 3'd0,
    OR_FUTURE_TIMESTAMP   = 3'd1,
    OR_SAMPLE_TOO_OLD     = 3'd2,
    OR_FRESH              = 3'd3,
    OR_SEQUENCE_GAP       = 3'd4,
    OR_SNAPSHOT_SKEW      = 3'd5
  } obs_reason_e;

  // --- Snapshot validity (sensor_fabric.FabricValidity) -----------------
  // Encoding: 0 is NOT "valid". Reset/unknown never reads as healthy
  // (FSCP-S-001).
  typedef enum logic [1:0] {
    FV_INVALID  = 2'd0,
    FV_DEGRADED = 2'd1,
    FV_VALID    = 2'd2
  } fabric_validity_e;

  // --- State validity seen by the governor (contracts.DataValidity) -----
  typedef enum logic [2:0] {
    DV_INVALID  = 3'd0,
    DV_DEGRADED = 3'd1,
    DV_STALE    = 3'd2,
    DV_MISSING  = 3'd3,
    DV_VALID    = 3'd4
  } data_validity_e;

  // --- Governor decision kind (contracts.DecisionKind) ------------------
  // Encoding: 0 is REJECT so a cleared/reset register fails closed.
  typedef enum logic [1:0] {
    DK_REJECT    = 2'd0,
    DK_DEGRADED  = 2'd1,
    DK_CONSTRAIN = 2'd2,
    DK_ACCEPT    = 2'd3
  } decision_kind_e;

  // --- Governor reason codes (governor.py) -------------------------------
  // Codes >= RC_POLICY_BASE are passed through from the policy assessment.
  localparam logic [REASON_W-1:0] RC_NONE                  = 8'h00; // "missing_policy_reason"
  localparam logic [REASON_W-1:0] RC_SUPERVISOR_UNHEALTHY  = 8'h01;
  localparam logic [REASON_W-1:0] RC_DEADLINE_MISSED       = 8'h02;
  localparam logic [REASON_W-1:0] RC_STATE_INVALID         = 8'h03;
  localparam logic [REASON_W-1:0] RC_STATE_DEGRADED        = 8'h04;
  localparam logic [REASON_W-1:0] RC_STATE_STALE_FLAG      = 8'h05;
  localparam logic [REASON_W-1:0] RC_STATE_MISSING         = 8'h06;
  localparam logic [REASON_W-1:0] RC_STATE_FUTURE_TS       = 8'h07;
  localparam logic [REASON_W-1:0] RC_STATE_STALE_AGE       = 8'h08;
  localparam logic [REASON_W-1:0] RC_MISSING_POLICY_REASON = 8'h09;
  localparam logic [REASON_W-1:0] RC_POLICY_BASE           = 8'h40;

  // --- Mock boundary reject reasons (FSCP-F-006) -------------------------
  typedef enum logic [2:0] {
    MB_RECORDED      = 3'd0,
    MB_NOT_PERMITTED = 3'd1, // reject / degraded decisions
    MB_UNAUTHORIZED  = 3'd2, // not issued by the governor port
    MB_STALE         = 3'd3, // decision too old at the boundary
    MB_MALFORMED     = 3'd4, // missing reason code or bad encoding
    MB_FULL          = 3'd5  // record buffer full (explicit, never overwrite)
  } boundary_status_e;

endpackage
