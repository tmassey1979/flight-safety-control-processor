"""Generate golden vectors for fscp_command_governor from src/fscp/governor.py.

Line format (decimal integers):
  <req_id> <state_seq> <state_ts> <state_validity> <permitted> <constrained>
  <policy_reason> <sup_healthy> <deadline_met> <now> <max_age>
  <exp_kind> <exp_reason>

Usage: python -I hw/scripts/gen_governor_vectors.py OUT_FILE [--seed N] [--count N]
"""
import argparse
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))

from fscp.contracts import (  # noqa: E402
    DataValidity, DecisionKind, HealthStatus, IntentRequest, PolicyAssessment, StateSnapshot,
)
from fscp.governor import evaluate_request  # noqa: E402

# Encodings must match hw/rtl/fscp_pkg.sv
DV = {DataValidity.INVALID: 0, DataValidity.DEGRADED: 1, DataValidity.STALE: 2,
      DataValidity.MISSING: 3, DataValidity.VALID: 4}
DK = {DecisionKind.REJECT: 0, DecisionKind.DEGRADED_RESPONSE: 1,
      DecisionKind.CONSTRAIN: 2, DecisionKind.ACCEPT: 3}
GOV_RC = {"supervisor_unhealthy": 0x01, "deadline_missed": 0x02, "state_invalid": 0x03,
          "state_degraded": 0x04, "state_stale": None, "state_missing": 0x06,
          "state_timestamp_in_future": 0x07, "missing_policy_reason": 0x09}
POLICY_BASE = 0x40
POLICY_NAMES = [f"policy_{k}" for k in range(8)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=2)
    ap.add_argument("--count", type=int, default=5000)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    lines = []
    for i in range(args.count):
        validity = rng.choice(list(DV)) if rng.random() < 0.3 else DataValidity.VALID
        now = rng.randrange(10_000, 1_000_000)
        max_age = rng.choice((0, 100, 1_000, 10_000))
        ts = max(0, now - rng.randrange(0, 2 * max_age + 2)) if rng.random() > 0.05 else now + rng.randrange(1, 500)
        pidx = rng.randrange(len(POLICY_NAMES)) if rng.random() > 0.05 else None
        permitted, constrained = rng.random() > 0.25, rng.random() < 0.3
        healthy, deadline = rng.random() > 0.05, rng.random() > 0.05
        seq = rng.randrange(0, 2**32)

        decision = evaluate_request(
            IntentRequest(str(i), now, "abstract"),
            StateSnapshot(seq, ts, validity, "n/a"),
            PolicyAssessment(permitted, constrained, POLICY_NAMES[pidx] if pidx is not None else ""),
            HealthStatus(healthy, deadline, ""),
            now_ns=now, max_state_age_ns=max_age,
        )
        reason = decision.reason_code
        if reason in POLICY_NAMES:
            rc = POLICY_BASE + POLICY_NAMES.index(reason)
        elif reason == "state_stale":
            # Python uses one string for the STALE flag and for excessive age;
            # the RTL distinguishes them (0x05 flag, 0x08 age).
            rc = 0x05 if validity is DataValidity.STALE else 0x08
        else:
            rc = GOV_RC[reason]
        prc = POLICY_BASE + pidx if pidx is not None else 0
        lines.append(" ".join(map(str, (
            i & 0xFFFF, seq, ts, DV[validity], int(permitted), int(constrained), prc,
            int(healthy), int(deadline), now, max_age, DK[decision.kind], rc))))
    pathlib.Path(args.out).write_text("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} vectors to {args.out}")


if __name__ == "__main__":
    main()
