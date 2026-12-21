"""Bit-exact fixed-point twin of the PL mixer (hw/rtl/fscp_mixer.sv).

Same allocation as mixer.Mixer (pseudo-inverse, attitude priority), in integer arithmetic
that the RTL reproduces exactly:
- forces, torques, thrust limit: signed Q16.16 (F_FRAC = 16);
- pseudo-inverse entries and 1/u: signed Q8.24 (P_FRAC = 24);
- every multiply is a full-width product followed by an arithmetic right shift (floor).
Inputs are clamped first (thrust to [0, n * t_max], |torque| <= TAU_MAX) so that no
internal value exceeds the RTL widths.

Configuration tables cover each layout with no failed motor and with any single failed
motor. A layout code, motor count or failure mask with no table entry is invalid and
gives all-zero outputs (FSCP-F-011, FSCP-S-008). For a single failure the layout cannot
absorb (quad), the base table is used with the failed slot forced to zero and
reconfig_ok = 0 (best effort, S-011 limit).
"""
from __future__ import annotations

from dataclasses import dataclass

from .mixer import Layout, LayoutError, Mixer

F_FRAC = 16
P_FRAC = 24
N_SLOTS = 8
TAU_MAX = 256 << F_FRAC             # 256 N m
LAYOUT_CODES = {1: (Layout.QUAD_X, 4), 2: (Layout.HEX_X, 6), 3: (Layout.OCTO_X, 8), 4: (Layout.COAX_X8, 8)}
# (yaw enabled, attitude right-shift, attitude enabled) per saturation stage
STAGES = ((1, 0, 1), (0, 0, 1), (0, 1, 1), (0, 2, 1), (0, 0, 0))


def q(x: float, frac: int) -> int:
    return int(round(x * (1 << frac)))


@dataclass(frozen=True)
class MixTable:
    valid: bool
    active: int                     # bit mask of slots driven
    p: tuple                        # N_SLOTS x 4 (thrust, roll, pitch, yaw) Q8.24
    inv_u: tuple                    # N_SLOTS, Q8.24 (0 for inactive slots)


EMPTY = MixTable(False, 0, tuple((0, 0, 0, 0) for _ in range(N_SLOTS)), tuple(0 for _ in range(N_SLOTS)))


def build_tables(arm: float, k_m: float) -> dict[tuple[int, int], MixTable]:
    """Tables keyed by (layout code 1..4, failure f): f = 0 none, f = k + 1 motor k failed."""
    tables: dict[tuple[int, int], MixTable] = {}
    for code, (layout, n) in LAYOUT_CODES.items():
        for f in range(n + 1):
            disabled = frozenset() if f == 0 else frozenset({f - 1})
            try:
                mx = Mixer(layout, arm, k_m, 1.0, n, disabled)
            except LayoutError:
                continue
            p = [(0, 0, 0, 0)] * N_SLOTS
            inv = [0] * N_SLOTS
            for j, i in enumerate(mx.active):
                row = mx._p[j]
                p[i] = tuple(q(v, P_FRAC) for v in row)
                inv[i] = 0 if row[0] == 0.0 else q(1.0 / row[0], P_FRAC)  # 0 = no collective share
            active = sum(1 << i for i in mx.active)
            tables[(code, f)] = MixTable(True, active, tuple(p), tuple(inv))
    return tables


def select(tables, layout_code: int, motor_count: int, failed_mask: int) -> tuple[MixTable, bool, bool]:
    """Returns (table, layout_valid, reconfig_ok)."""
    if layout_code not in LAYOUT_CODES or LAYOUT_CODES[layout_code][1] != motor_count:
        return EMPTY, False, False
    n = motor_count
    if failed_mask >> n:
        return EMPTY, False, False
    if failed_mask == 0:
        return tables[(layout_code, 0)], True, True
    if failed_mask & (failed_mask - 1):          # two or more failures: no table
        return EMPTY, False, False
    k = failed_mask.bit_length() - 1
    if (layout_code, k + 1) in tables:
        return tables[(layout_code, k + 1)], True, True
    base = tables[(layout_code, 0)]
    return MixTable(True, base.active & ~failed_mask, base.p, base.inv_u), True, False


def _clamp(x: int, lo: int, hi: int) -> int:
    return lo if x < lo else hi if x > hi else x


def mix_fixed(table: MixTable, valid: bool, thrust: int, tau_l: int, tau_m: int, tau_n: int,
              t_max: int) -> tuple[list[int], bool]:
    """Integer mixer. Returns (per-slot thrust Q16.16, saturated)."""
    out = [0] * N_SLOTS
    if not valid:
        return out, False
    n_act = bin(table.active).count("1")
    thrust_in = thrust
    thrust = _clamp(thrust, 0, n_act * t_max)
    tau = (_clamp(tau_l, -TAU_MAX, TAU_MAX), _clamp(tau_m, -TAU_MAX, TAU_MAX), _clamp(tau_n, -TAU_MAX, TAU_MAX))
    clamped = thrust != thrust_in or tau != (tau_l, tau_m, tau_n)
    for stage, (yaw_en, shift, att_en) in enumerate(STAGES):
        a = [0] * N_SLOTS
        lo, hi = None, None
        infeasible = False
        for i in range(N_SLOTS):
            if not (table.active >> i) & 1:
                continue
            p = table.p[i]
            acc = p[1] * tau[0] + p[2] * tau[1] + (p[3] * tau[2] if yaw_en else 0)
            a[i] = (acc >> (P_FRAC + shift)) if att_en else 0
            inv = table.inv_u[i]
            if inv == 0:                       # no collective share: c cannot fix this motor
                infeasible = infeasible or not 0 <= a[i] <= t_max
                continue
            lo_i = (-a[i] * inv) >> P_FRAC
            hi_i = ((t_max - a[i]) * inv) >> P_FRAC
            if inv < 0:
                lo_i, hi_i = hi_i, lo_i
            lo = lo_i if lo is None else max(lo, lo_i)
            hi = hi_i if hi is None else min(hi, hi_i)
        if lo is None:                         # every active motor has u = 0 (not a real layout)
            return out, False
        if not infeasible and lo <= hi:
            c = _clamp(thrust, lo, hi)
            for i in range(N_SLOTS):
                if (table.active >> i) & 1:
                    out[i] = _clamp(a[i] + ((c * table.p[i][0]) >> P_FRAC), 0, t_max)
            return out, clamped or stage > 0 or c != thrust
    raise AssertionError("final stage is always feasible")
