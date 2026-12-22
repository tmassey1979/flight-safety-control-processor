"""Generate golden vectors for the sample validator + snapshot assembler RTL.

The expected results come from the reference Python model
(src/fscp/sensor_fabric.py), so the RTL is checked against the same
behavior the offline tests already cover. Output is a plain text file
read by hw/tb/tb_fscp_fabric_golden.sv.

Line formats (all integers, decimal):
  I <src> <seq> <ts> <ver> <digest> <integrity> <now> <expected_status>
  S <now> <fabric_validity> <skew_present> <skew> then per source:
        <validity> <reason> <seq> <age>
Ages are written as 0 for MISSING/INVALID sources (not compared).

Usage: python -I hw/scripts/gen_fabric_vectors.py OUT_FILE [--seed N] [--ops N]
"""
import argparse
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))

from fscp.sensor_fabric import (  # noqa: E402
    FabricValidity, SampleStatus, SensorFabric, SensorPolicy, SensorSample, SourceValidity,
)

NUM_SRC = 4
MAX_AGE_NS = (1_000, 2_000, 5_000, 20_000)  # must match tb parameters
MAX_SKEW_NS = 3_000

STATUS = {
    SampleStatus.ACCEPTED: 0, SampleStatus.UNKNOWN_SOURCE: 1,
    SampleStatus.INTEGRITY_FAILURE: 2, SampleStatus.FUTURE_TIMESTAMP: 3,
    SampleStatus.DUPLICATE_SEQUENCE: 4, SampleStatus.OUT_OF_ORDER_SEQUENCE: 5,
    SampleStatus.TIMESTAMP_REGRESSION: 6,
}
SRC_VALIDITY = {SourceValidity.VALID: 0, SourceValidity.MISSING: 1,
                SourceValidity.STALE: 2, SourceValidity.INVALID: 3}
FAB_VALIDITY = {FabricValidity.INVALID: 0, FabricValidity.DEGRADED: 1, FabricValidity.VALID: 2}
REASON = {"no_accepted_sample": 0, "future_timestamp": 1, "sample_too_old": 2,
          "fresh": 3, "sequence_gap_detected": 4, "snapshot_timestamp_skew": 5}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ops", type=int, default=4000)
    args = ap.parse_args()
    rng = random.Random(args.seed)

    fabric = SensorFabric(
        tuple(SensorPolicy(f"s{i}", MAX_AGE_NS[i]) for i in range(NUM_SRC)),
        max_skew_ns=MAX_SKEW_NS,
    )
    seq = [0] * NUM_SRC
    ts = [0] * NUM_SRC
    now = 10_000
    lines = []
    for _ in range(args.ops):
        now += rng.choice((0, 50, 200, 700, 1500, 4000))
        if rng.random() < 0.08:
            # Refresh every source contiguously so VALID snapshots occur.
            for k in range(NUM_SRC):
                sample = SensorSample(f"s{k}", seq[k] + 1, now, 1, "d", True)
                status = fabric.ingest(sample, now_ns=now)
                if status is SampleStatus.ACCEPTED:
                    seq[k], ts[k] = seq[k] + 1, now
                lines.append(f"I {k} {seq[k] if status is SampleStatus.ACCEPTED else seq[k] + 1} {now} 1 1 1 {now} {STATUS[status]}")
            continue
        if rng.random() < 0.2:
            # Occasionally look back in time to exercise INVALID observations.
            snap_now = now - rng.randrange(1, 800) if rng.random() < 0.1 else now
            snap = fabric.snapshot(now_ns=snap_now)
            fields = ["S", snap_now, FAB_VALIDITY[snap.validity],
                      int(snap.max_timestamp_skew_ns is not None),
                      snap.max_timestamp_skew_ns or 0]
            for obs in snap.observations:
                age = obs.age_ns if obs.validity in (SourceValidity.VALID, SourceValidity.STALE) else 0
                fields += [SRC_VALIDITY[obs.validity], REASON[obs.reason], obs.sequence or 0, age]
            lines.append(" ".join(map(str, fields)))
            continue

        src = rng.randrange(NUM_SRC) if rng.random() > 0.03 else rng.randrange(NUM_SRC, 16)
        i = src if src < NUM_SRC else 0
        roll = rng.random()
        s_seq, s_ts = seq[i] + 1, min(now, ts[i] + rng.randrange(0, 1500))
        if roll < 0.08:
            s_seq = seq[i]                                  # duplicate
        elif roll < 0.14:
            s_seq = max(0, seq[i] - rng.randrange(1, 4))    # out of order
        elif roll < 0.22:
            s_seq = seq[i] + rng.randrange(2, 6)            # gap
        elif roll < 0.27:
            s_ts = max(0, ts[i] - rng.randrange(1, 500))    # regression
        elif roll < 0.31:
            s_ts = now + rng.randrange(1, 1000)             # future
        ver = 0 if rng.random() < 0.02 else rng.randrange(1, 4)
        digest = 0 if rng.random() < 0.02 else 1
        integ = 0 if rng.random() < 0.03 else 1

        sample = SensorSample(f"s{src}", s_seq, s_ts, ver, "d" if digest else "", bool(integ))
        status = fabric.ingest(sample, now_ns=now)
        if status is SampleStatus.ACCEPTED:
            seq[i], ts[i] = s_seq, s_ts
        lines.append(f"I {src} {s_seq} {s_ts} {ver} {digest} {integ} {now} {STATUS[status]}")

    pathlib.Path(args.out).write_text("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} vectors to {args.out}")


if __name__ == "__main__":
    main()
