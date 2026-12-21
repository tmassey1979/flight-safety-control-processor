"""State estimator reference for the PL (ADR 0010): attitude, altitude, position, obstacles.

Complementary filters chosen for a small, bounded, fixed-point-friendly RTL implementation:
- attitude: Mahony-style quaternion filter (gyro integration, accelerometer tilt correction,
  gyro-bias integral);
- vertical: second-order complementary filter of world vertical acceleration with the
  downward range sensor (preferred, low altitude) or the barometer;
- horizontal: second-order complementary filter of world acceleration with GNSS.
Every output carries an explicit validity flag (FSCP-F-004, FSCP-S-001).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import vecmath as vm
from .vehicle import G, SensorFrame


@dataclass(frozen=True)
class EstimatorParams:
    att_kp: float = 1.0
    att_ki: float = 0.05
    acc_gate: float = 0.15          # accept tilt correction when | |g_meas|/g - 1 | below this
    lin_acc_tau: float = 0.15       # s, low-pass on GNSS-derived linear acceleration
    alt_k1: float = 3.0             # per second, altitude correction (applied per sample)
    alt_k2: float = 3.0
    pos_k1: float = 2.0
    pos_k2: float = 1.0
    gnss_timeout: float = 0.5       # s
    alt_timeout: float = 0.5
    radar_timeout: float = 0.25


@dataclass
class EstimatedState:
    q: vm.Quat = (1.0, 0.0, 0.0, 0.0)
    w: vm.Vec = (0.0, 0.0, 0.0)
    p: vm.Vec = (0.0, 0.0, 0.0)
    v: vm.Vec = (0.0, 0.0, 0.0)
    attitude_valid: bool = False
    altitude_valid: bool = False
    position_valid: bool = False
    obstacles_valid: bool = False
    obstacles: list[float | None] = field(default_factory=list)
    imus_valid: int = 0
    altitude_source: str | None = None   # "range", "baro", "gnss" or None


class Estimator:
    def __init__(self, params: EstimatorParams = EstimatorParams(), sectors: int = 8):
        self.k = params
        self.x = EstimatedState(obstacles=[None] * sectors)
        self.bias: vm.Vec = (0.0, 0.0, 0.0)
        self.t_alt = self.t_gnss = self.t_radar = -1e9
        self.t_primary_alt = -1e9
        self.t_prev: float | None = None
        self.a_lin: vm.Vec = (0.0, 0.0, 0.0)   # world linear acceleration from GNSS velocity
        self.v_gnss_prev: vm.Vec | None = None
        self.t_gnss_prev = 0.0

    def update(self, f: SensorFrame) -> EstimatedState:
        k, x = self.k, self.x
        dt = 0.0 if self.t_prev is None else f.t - self.t_prev
        self.t_prev = f.t
        samples = [s for s in f.imu if s is not None]
        x.imus_valid = len(samples)
        if not samples:
            # No inertial data: attitude cannot be propagated (documented coverage limit, S-011).
            x.attitude_valid = False
            return x
        n = float(len(samples))
        gyro = vm.scale(vm.add(samples[0][0], samples[1][0]) if len(samples) > 1 else samples[0][0], 1.0 / n)
        acc = vm.scale(vm.add(samples[0][1], samples[1][1]) if len(samples) > 1 else samples[0][1], 1.0 / n)

        # Attitude. Gravity in body = R^T * a_lin - f (specific force f = a - g). Without
        # GNSS, a_lin decays to zero and the filter falls back to f = -g (hover assumption).
        w = vm.sub(gyro, self.bias)
        g_body = vm.sub(vm.q_rotate_inv(x.q, self.a_lin), acc)
        a_norm = vm.norm(g_body)
        if a_norm > 0.0 and abs(a_norm / G - 1.0) < k.acc_gate:
            meas = vm.scale(g_body, 1.0 / a_norm)                   # measured "down" in body
            pred = vm.q_rotate_inv(x.q, (0.0, 0.0, 1.0))             # predicted "down" in body
            e = vm.cross(meas, pred)
            w = vm.add(w, vm.scale(e, k.att_kp))
            self.bias = vm.sub(self.bias, vm.scale(e, k.att_ki * dt))
        x.q = vm.q_integrate(x.q, w, dt)
        x.w = vm.sub(gyro, self.bias)
        x.attitude_valid = True

        # Translational prediction.
        a_world = vm.add(vm.q_rotate(x.q, acc), (0.0, 0.0, G))
        x.v = vm.add(x.v, vm.scale(a_world, dt))
        x.p = vm.add(x.p, vm.scale(x.v, dt))

        # Vertical correction: range finder preferred, barometer otherwise.
        alt_meas = f.range_down if f.range_down is not None else f.baro_alt
        if alt_meas is not None:
            err = -alt_meas - x.p[2]
            sample_dt = max(dt, 0.001) if f.range_down is not None else 0.02
            x.p = (x.p[0], x.p[1], x.p[2] + k.alt_k1 * sample_dt * err)
            x.v = (x.v[0], x.v[1], x.v[2] + k.alt_k2 * sample_dt * err)
            self.t_alt = self.t_primary_alt = f.t
            x.altitude_source = "range" if f.range_down is not None else "baro"
        primary = f.t - self.t_primary_alt <= k.alt_timeout

        # Horizontal correction from GNSS.
        if f.gnss is not None:
            (gp, gv) = f.gnss
            if self.v_gnss_prev is not None and f.t > self.t_gnss_prev:
                raw = vm.scale(vm.sub(gv, self.v_gnss_prev), 1.0 / (f.t - self.t_gnss_prev))
                a = min(1.0, (f.t - self.t_gnss_prev) / (k.lin_acc_tau + f.t - self.t_gnss_prev))
                self.a_lin = vm.add(self.a_lin, vm.scale(vm.sub(raw, self.a_lin), a))
            self.v_gnss_prev, self.t_gnss_prev = gv, f.t
            # GNSS vertical velocity always helps; GNSS height is the fallback altitude source.
            x.v = (x.v[0], x.v[1], x.v[2] + 0.2 * (gv[2] - x.v[2]))
            if not primary:
                x.p = (x.p[0], x.p[1], x.p[2] + 0.3 * (gp[2] - x.p[2]))
                self.t_alt = f.t
                x.altitude_source = "gnss"
            blend = 0.1  # GNSS sample period [s]
            x.p = (x.p[0] + k.pos_k1 * blend * (gp[0] - x.p[0]), x.p[1] + k.pos_k1 * blend * (gp[1] - x.p[1]), x.p[2])
            x.v = (x.v[0] + k.pos_k2 * blend * 4 * (gv[0] - x.v[0]), x.v[1] + k.pos_k2 * blend * 4 * (gv[1] - x.v[1]), x.v[2])
            self.t_gnss = f.t
        x.position_valid = f.t - self.t_gnss <= k.gnss_timeout
        x.altitude_valid = f.t - self.t_alt <= k.alt_timeout
        if not x.altitude_valid:
            x.altitude_source = None
        if not x.position_valid:
            self.a_lin = vm.scale(self.a_lin, max(0.0, 1.0 - dt / 0.5))
            self.v_gnss_prev = None

        if f.obstacles is not None:
            x.obstacles = list(f.obstacles)
            self.t_radar = f.t
        x.obstacles_valid = f.t - self.t_radar <= k.radar_timeout
        return x
