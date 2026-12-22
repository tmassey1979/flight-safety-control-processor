"""Golden vectors for fscp_mixer from the bit-exact twin src/fscp/flight/fixed_mixer.py.

Line format (decimal integers):
  <layout_code> <motor_count> <failed_mask> <thrust> <tau_l> <tau_m> <tau_n> <t_max>
  <m0> ... <m7> <saturated> <layout_valid> <reconfig_ok>
Usage: python -I hw/scripts/gen_mixer_vectors.py OUT_FILE [--seed N] [--count N]
"""
import argparse
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from fscp.flight.fixed_mixer import F_FRAC, LAYOUT_CODES, build_tables, mix_fixed, select  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--count", type=int, default=4000)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    tables = build_tables(0.30, 0.016)   # must match the committed fscp_mixer_tables.svh
    one = 1 << F_FRAC
    lines = []
    for k in range(a.count):
        code = rng.choice([1, 2, 3, 4] * 6 + [0, 5, 6, 7])
        n = LAYOUT_CODES.get(code, (None, rng.choice([4, 6, 8])))[1]
        count = n if rng.random() < 0.92 else rng.choice([0, 3, 4, 5, 6, 7, 8, 9, 15])
        r = rng.random()
        if r < 0.6:
            mask = 0
        elif r < 0.9:
            mask = 1 << rng.randrange(8)
        else:
            mask = rng.randrange(256)
        t_max = rng.choice([5, 10, 15, 20]) * one
        hover = rng.uniform(-0.2, 1.2) * n * t_max * 0.5
        span = rng.choice([0.05, 0.5, 2.0, 10.0, 400.0])
        thrust = int(hover)
        taus = [int(rng.uniform(-span, span) * one) for _ in range(3)]
        if k % 50 == 0:
            taus = [rng.choice([-(1 << 31), (1 << 31) - 1, 0]) for _ in range(3)]
        tbl, lv, rok = select(tables, code, count, mask)
        out, sat = mix_fixed(tbl, lv, thrust, *taus, t_max)
        lines.append(" ".join(map(str, [code, count, mask, thrust, *taus, t_max, *out, int(sat), int(lv), int(rok)])))
    pathlib.Path(a.out).write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
