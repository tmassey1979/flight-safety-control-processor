"""Motor layouts and control allocation for up to 8 motors (FSCP-F-011, FSCP-F-012).

Body frame is FRD (x forward, y right, z down). Motor i thrusts along -z at (x_i, y_i):
    roll moment  L = -y_i * T_i
    pitch moment M =  x_i * T_i
    yaw moment   N =  s_i * k_m * T_i   (s_i = +1 for a counter-clockwise prop seen from above)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from .vecmath import solve_linear

MAX_MOTORS = 8


class Layout(Enum):
    QUAD_X = "quad_x"
    HEX_X = "hex_x"
    OCTO_X = "octo_x"
    COAX_X8 = "coax_x8"


@dataclass(frozen=True)
class Motor:
    x: float
    y: float
    spin: int  # +1 CCW (yaw torque nose-right), -1 CW


def _ring(n: int, first_deg: float, arm: float) -> list[Motor]:
    motors = []
    for k in range(n):
        a = math.radians(first_deg + 360.0 * k / n)
        motors.append(Motor(arm * math.cos(a), arm * math.sin(a), +1 if k % 2 == 0 else -1))
    return motors


def layout_motors(layout: Layout, arm: float) -> list[Motor]:
    if layout is Layout.QUAD_X:
        return _ring(4, 45.0, arm)
    if layout is Layout.HEX_X:
        return _ring(6, 30.0, arm)
    if layout is Layout.OCTO_X:
        return _ring(8, 22.5, arm)
    if layout is Layout.COAX_X8:
        top = _ring(4, 45.0, arm)
        return top + [Motor(m.x, m.y, -m.spin) for m in top]
    raise ValueError(f"unknown layout {layout!r}")


class LayoutError(ValueError):
    """Layout is unknown, inconsistent, or cannot control all four axes."""


@dataclass
class MixResult:
    thrusts: list[float]      # per-motor thrust command [N], 0 for disabled motors
    saturated: bool           # torque or thrust request had to be reduced
    collective: float         # total thrust actually allocated [N]


class Mixer:
    """Allocates [thrust, roll, pitch, yaw] to motor thrusts with attitude priority.

    Construction fails closed: an unknown layout, a motor count that disagrees with the
    configured count, more than 8 motors, or a geometry (after disabling failed motors)
    that cannot produce independent roll/pitch/yaw/thrust raises LayoutError, and the
    caller keeps the outputs off (FSCP-F-011, FSCP-S-008).
    """

    def __init__(self, layout: Layout, arm: float, k_m: float, t_max: float,
                 configured_count: int, disabled: frozenset[int] = frozenset(), eff=None):
        """eff: configured thrust per commanded newton for each motor (e.g. 0.7 for a lower
        coaxial rotor). Allocation is done in real thrust and divided back out. None = 1.0."""
        if not isinstance(layout, Layout):
            raise LayoutError("unknown layout")
        motors = layout_motors(layout, arm)
        if len(motors) != configured_count or not 0 < configured_count <= MAX_MOTORS:
            raise LayoutError(f"layout {layout.value} has {len(motors)} motors, configured {configured_count}")
        if any(i < 0 or i >= len(motors) for i in disabled):
            raise LayoutError("disabled motor index out of range")
        self.layout, self.motors, self.t_max, self.disabled = layout, motors, t_max, disabled
        self.active = [i for i in range(len(motors)) if i not in disabled]
        self.eff = tuple(eff) if eff is not None else (1.0,) * len(motors)
        if len(self.eff) != len(motors) or not all(0.2 <= e <= 1.0 for e in self.eff):
            raise LayoutError("bad motor efficiency table")
        # Effectiveness matrix B (4 x n_active): rows thrust, L, M, N.
        b = [[1.0 for _ in self.active],
             [-motors[i].y for i in self.active],
             [motors[i].x for i in self.active],
             [motors[i].spin * k_m for i in self.active]]
        self._p = self._pinv(b)
        # Yaw-free allocation (rows thrust, L, M only): used when roll/pitch cannot be met while
        # holding zero yaw torque, e.g. a hex with one motor out, where the zero-yaw solution
        # leaves the opposite motor with no collective share. Giving up heading keeps it level.
        self._p_free = [row[:3] + [0.0] for row in self._pinv(b[:3])]

    @staticmethod
    def _pinv(b: list[list[float]]) -> list[list[float]]:
        """Pseudo-inverse P = B^T (B B^T)^-1 (n x 4, missing rows padded with zero columns)."""
        rows, n = len(b), len(b[0])
        bbt = [[sum(b[r][k] * b[c][k] for k in range(n)) for c in range(rows)] for r in range(rows)]
        try:
            cols = [solve_linear(bbt, [1.0 if r == c else 0.0 for r in range(rows)]) for c in range(rows)]
        except ValueError as exc:
            raise LayoutError("geometry cannot control thrust, roll, pitch and yaw independently") from exc
        inv = [[cols[c][r] for c in range(rows)] for r in range(rows)]  # (B B^T)^-1
        p = [[sum(b[k][j] * inv[k][c] for k in range(rows)) for c in range(rows)] + [0.0] * (4 - rows)
             for j in range(n)]
        for row in p:  # snap numerically-zero coefficients to exact zero
            for c in range(4):
                if abs(row[c]) < 1e-9:
                    row[c] = 0.0
        return p

    def _alloc(self, wrench: tuple[float, float, float, float], free: bool = False) -> list[float]:
        return [sum(row[c] * wrench[c] for c in range(4)) for row in (self._p_free if free else self._p)]

    def mix(self, thrust: float, roll: float, pitch: float, yaw: float) -> MixResult:
        """Attitude-priority allocation: keep roll/pitch, then yaw, then collective thrust.
        When yaw is given up, the yaw-free allocation is used, so the yaw torque floats to
        whatever keeps roll and pitch (the vehicle may turn; heading is recovered later)."""
        saturated = False
        for yaw_scale, att_scale in ((1.0, 1.0), (0.0, 1.0), (0.0, 0.5), (0.0, 0.25), (0.0, 0.0)):
            free = yaw_scale == 0.0
            unit = self._alloc((1.0, 0.0, 0.0, 0.0), free)
            att = self._alloc((0.0, roll * att_scale, pitch * att_scale, yaw * yaw_scale), free)
            lo, hi = -math.inf, math.inf
            for j, (a, u) in enumerate(zip(att, unit)):  # 0 <= a + c*u <= t_max*eff (real thrust)
                tm = self.t_max * self.eff[self.active[j]]
                if abs(u) < 1e-9:        # motor carries no collective share (e.g. hex with one out)
                    if not 0.0 <= a <= tm:
                        lo, hi = math.inf, -math.inf
                    continue
                l_i, h_i = -a / u, (tm - a) / u
                if u < 0.0:
                    l_i, h_i = h_i, l_i
                lo, hi = max(lo, l_i), min(hi, h_i)
            if lo <= hi:
                c = min(max(thrust, lo), hi)
                saturated = saturated or c != thrust or yaw_scale < 1.0 or att_scale < 1.0
                out = [0.0] * len(self.motors)
                for j, i in enumerate(self.active):
                    out[i] = min(max(att[j] + c * unit[j], 0.0), self.t_max * self.eff[i]) / self.eff[i]
                return MixResult(out, saturated, sum(o * e for o, e in zip(out, self.eff)))
            saturated = True
        out = [0.0] * len(self.motors)
        for j, i in enumerate(self.active):
            out[i] = min(max(thrust * unit[j], 0.0), self.t_max * self.eff[i]) / self.eff[i]
        return MixResult(out, True, sum(o * e for o, e in zip(out, self.eff)))
