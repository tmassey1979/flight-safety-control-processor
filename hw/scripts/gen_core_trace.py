"""Generate a random cycle-by-cycle input trace for fscp_core.

The same trace is replayed on the RTL (hw/tb/tb_fscp_core_trace.sv) and on
the C# chip emulator (src/Fscp.ChipEmulator.TraceRunner); hw/run_sims.sh
diffs their per-cycle outputs. Expected values are NOT computed here: the
point is that two independent implementations agree on every cycle.

One line per clock cycle, whitespace separated:
  arst_n awvalid wvalid awaddr wdata wstrb bready arvalid araddr rready
  smp_valid src seq ts ver digest integrity
(awaddr/araddr/wdata/wstrb/ts in hex, the rest decimal)

Usage: python -I hw/scripts/gen_core_trace.py OUT [--seed N] [--cycles N]
"""
import argparse
import pathlib
import random

READABLE = [0x00, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30, 0x34, 0x80, 0x84, 0x88, 0x8C, 0x90,
            0x94, 0x98, 0x9C, 0xA0, 0xA4, 0xA8, 0xAC, 0xB0, 0xB4, 0xB8, 0xBC,
            0x40, 0x44, 0x48, 0x4C, 0xC0, 0xC4, 0xC8, 0xCC, 0xE0, 0xE4, 0xE8, 0xEC]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cycles", type=int, default=20000)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    lines: list[str] = []
    now = 0
    seq = [0] * 5
    last_ts = [0] * 5

    def cyc(arst=1, aw=None, ar=None, smp=None, bready=1, rready=1):
        nonlocal now
        awv, awaddr, wdata, wstrb = (0, 0, 0, 0xF) if aw is None else (1, *aw)
        arv, araddr = (0, 0) if ar is None else (1, ar)
        sv, src, sq, ts, ver, dig, integ = (0, 0, 0, 0, 0, 0, 0) if smp is None else (1, *smp)
        assert ts >= 0 and seq_ok(sq), (ts, sq)
        lines.append(f"{arst} {awv} {awv} {awaddr:x} {wdata:x} {wstrb:x} {bready} {arv} {araddr:x} {rready} "
                     f"{sv} {src} {sq} {ts:x} {ver} {dig} {integ}")
        now = now + 10 if arst else 0

    def seq_ok(v):
        return 0 <= v < (1 << 32)

    def sample():
        src = rng.randrange(4) if rng.random() > 0.03 else rng.randrange(4, 16)
        i = min(src, 4)
        roll = rng.random()
        seq[i] += 0 if roll < 0.06 else (3 if roll < 0.08 else 1)
        ts = max(0, now - rng.randrange(0, 300))
        if roll > 0.97 and last_ts[i] > 100:
            ts = last_ts[i] - rng.randrange(1, 100)
        elif roll > 0.95:
            ts = now + rng.randrange(1, 200)          # future
        else:
            ts = max(ts, last_ts[i])
        last_ts[i] = ts
        return (src, seq[i] & 0xFFFFFFFF, ts, 0 if rng.random() < 0.02 else 1,
                1, 0 if rng.random() < 0.02 else 1)

    def maybe_sample():
        return sample() if rng.random() < 0.25 else None

    def skew_edge_case():
        # On a freshly reset chip: skew exactly at the limit (VALID), then one
        # past it (DEGRADED, reasons SNAPSHOT_SKEW).
        for k in range(5):
            seq[k] = 0; last_ts[k] = 0
        for _ in range(300):        # let the timebase pass the largest skew offset
            cyc()
        for delta in (1000, 1001):
            cyc(aw=(0x24, 1000, 0xF)); cyc()
            base = now - 100          # generator time runs ~30 ns ahead of the chip (reset sync)
            for k in range(4):
                seq[k] += 1
                t = base - (delta if k == 0 else 0)
                last_ts[k] = t
                cyc(smp=(k, seq[k], t, 1, 1, 1))
            for _ in range(6):
                cyc()
            cyc(aw=(0x04, 0x2, 0xF)); cyc()
            for addr in (0x88, 0xA8, 0xC0, 0xC4):
                cyc(ar=addr); cyc()
        cyc(aw=(0x24, 20_000, 0xF)); cyc()

    for _ in range(3):
        cyc(arst=0)
    for _ in range(5):
        cyc()

    config = [(0x1C, 400_000), (0x20, 400_000), (0x24, 20_000), (0x28, 0), (0x2C, 4000), (0x30, 4)]
    config += [(0x40 + 4 * k, 60_000) for k in range(4)]
    for addr, val in config:
        cyc(aw=(addr, val, 0xF))
        cyc()
    skew_edge_case()

    while len(lines) < a.cycles:
        op = rng.random()
        if op < 0.25:
            cyc(aw=(0x04, 0x8, 0xF), smp=maybe_sample()); cyc(smp=maybe_sample())          # heartbeat
        elif op < 0.35:
            cyc(aw=(0x04, 0x2, 0xF), smp=maybe_sample()); cyc(smp=maybe_sample())          # snapshot
        elif op < 0.55:                                                                     # intent
            intent = (rng.randrange(1 << 16) | (rng.choice([0x05] + list(range(0x40, 0x48))) << 16)
                      | ((rng.random() > 0.2) << 24) | ((rng.random() < 0.3) << 25))
            cyc(aw=(0x18, intent, 0xF)); cyc()
            cyc(aw=(0x04, 0x4, 0xF), smp=maybe_sample()); cyc(smp=maybe_sample())
            for addr in (0x8C, 0x90, 0x88, 0x9C, 0xA0, 0xAC):                               # observe outcome
                cyc(ar=addr, smp=maybe_sample()); cyc(smp=maybe_sample())
        elif op < 0.70:
            cyc(ar=rng.choice(READABLE) if rng.random() > 0.05 else rng.randrange(256),
                smp=maybe_sample())
            cyc(smp=maybe_sample())
        elif op < 0.78:
            cyc(smp=sample())
        elif op < 0.81:                                                                     # AXI sample inject
            s = sample()
            for addr, val in ((0x08, s[1]), (0x0C, s[2] & 0xFFFFFFFF), (0x10, s[2] >> 32),
                              (0x14, s[0] | (s[3] << 8) | (s[4] << 16) | (s[5] << 17))):
                cyc(aw=(addr, val, 0xF)); cyc()
            cyc(aw=(0x04, 0x1, 0xF), smp=maybe_sample()); cyc()
        elif op < 0.83:
            cyc(aw=(0x04, 0x10, 0xF)); cyc()                                                 # pop record
        elif op < 0.84:
            cyc(aw=(0x34, rng.randrange(2), 0xF)); cyc()                                     # drain hold
        elif op < 0.85:
            cyc(aw=(rng.choice([0x1C, 0x24, 0x2C, 0x40]), rng.randrange(1 << 32),
                    rng.choice([0xF, 0x3, 0x1]))); cyc()                                     # odd config/strobe
        elif op < 0.87:                                                                     # back-to-back + backpressure
            cyc(aw=(0x04, 0x8, 0xF), ar=rng.choice(READABLE), bready=0, rready=0)
            cyc(aw=(0x04, 0x2, 0xF), ar=rng.choice(READABLE), bready=0, rready=0)
            cyc(); cyc()
        elif op < 0.995:
            for _ in range(rng.randrange(1, 40)):
                cyc(smp=maybe_sample())
        elif op < 0.998:
            # edge case: full queue receiving and draining in the same cycle
            cyc(aw=(0x34, 1, 0xF)); cyc()
            src = rng.randrange(4)
            for _ in range(10):
                seq[src] += 1; last_ts[src] = max(last_ts[src], now - 50)
                cyc(smp=(src, seq[src], last_ts[src], 1, 1, 1))
            cyc(aw=(0x34, 0, 0xF), smp=(src, seq[src] + 1, last_ts[src], 1, 1, 1)); seq[src] += 1
            for _ in range(6):
                seq[src] += 1
                cyc(smp=(src, seq[src], last_ts[src], 1, 1, 1))
            for addr in (0xC0 + 4 * src, 0x88, 0x94):
                cyc(ar=addr); cyc()
        else:
            # heartbeat loss (latches the supervisor fault), observe it, then reset the chip
            for _ in range(rng.randrange(4000, 6000)):
                cyc(smp=maybe_sample())
            for addr in (0x88, 0x8C):
                cyc(ar=addr); cyc()
            for _ in range(3):                      # kicks after the fault: must stay unhealthy
                cyc(aw=(0x04, 0x8, 0xF)); cyc()
                cyc(ar=0x88); cyc()
            cyc(aw=(0x18, 0x0140_1234, 0xF)); cyc(); cyc(aw=(0x04, 0x4, 0xF)); cyc()
            cyc(ar=0x8C); cyc()
            cyc(arst=0); cyc(arst=0)                                                         # reset pulse
            for addr in (0x88, 0x8C, 0x9C):
                cyc(ar=addr); cyc()
            for addr, val in config:
                cyc(aw=(addr, val, 0xF)); cyc()
            skew_edge_case()

    pathlib.Path(a.out).write_text("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} cycles to {a.out}")


if __name__ == "__main__":
    main()
