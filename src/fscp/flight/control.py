"""Cascaded flight-control reference for the PL (ADR 0010, FSCP-F-012, FSCP-F-014).

position -> velocity -> (obstacle limiter) -> acceleration -> attitude + collective
-> body rates -> torques -> mixer. Gains and limits are vehicle parameters held in
registers on the chip; the defaults here suit only the example simulation vehicle.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import vecmath as vm
from .estimator import EstimatedState
from .vehicle import G


@dataclass(frozen=True)
class ControlParams:
    pos_kp: float = 1.0
    vel_kp: float = 2.5
    vel_ki: float = 0.4
    vz_kp: float = 4.0
    vz_ki: float = 1.0
    att_kp: float = 7.0
    rate_kp: float = 18.0          # 1/s, rate-loop bandwidth
    rate_ki: float = 4.0
    rate_kd: float = 0.0
    max_tilt: float = math.radians(30.0)
    max_rate: float = math.radians(220.0)
    max_yaw_rate: float = math.radians(90.0)
    max_horiz_speed: float = 6.0
    max_climb: float = 2.5
    max_descent: float = 1.5
    max_horiz_acc: float = 5.0
    # Obstacle avoidance (FSCP-F-014)
    brake_acc: float = 2.0         # assumed achievable braking deceleration [m/s^2]
    min_obstacle_dist: float = 2.0 # keep-out distance [m]
    push_gain: float = 1.0         # 1/s, back-away speed per metre of intrusion
    blind_speed: float = 1.0       # horizontal speed cap when the obstacle picture is invalid
    # Owner, 2026-12-22: first flights have no radar pods. False is a deliberate, visible
    # configuration ("no obstacle sensors fitted"), reported at arming and in every status; it
    # is not a fault and not a silent bypass. F-014 applies again when the pods are fitted.
    obstacle_sensors_fitted: bool = True


@dataclass
class ControlOutput:
    thrust: float
    torque: vm.Vec
    tilt_limited: bool
    obstacle_limited: bool


def limit_velocity_for_obstacles(v_sp: vm.Vec, yaw: float, obstacles: list[float | None],
                                 valid: bool, c: ControlParams) -> tuple[vm.Vec, bool]:
    """Limit horizontal velocity toward each sector so the vehicle can stop before the keep-out
    distance: v_toward <= sqrt(2 * a_brake * (d - d_min)); inside the keep-out, move away."""
    vx, vy, vz = v_sp
    limited = False
    if not valid:
        h = math.hypot(vx, vy)
        if h > c.blind_speed:
            vx, vy, limited = vx * c.blind_speed / h, vy * c.blind_speed / h, True
        return (vx, vy, vz), limited
    n = len(obstacles)
    for k, d in enumerate(obstacles):
        if d is None:
            continue
        ang = yaw + 2.0 * math.pi * k / n
        ux, uy = math.cos(ang), math.sin(ang)
        toward = vx * ux + vy * uy
        if d > c.min_obstacle_dist:
            allowed = math.sqrt(2.0 * c.brake_acc * (d - c.min_obstacle_dist))
        else:
            allowed = -c.push_gain * (c.min_obstacle_dist - d)
        if toward > allowed:
            vx, vy = vx - (toward - allowed) * ux, vy - (toward - allowed) * uy
            limited = True
    return (vx, vy, vz), limited


class Controller:
    def __init__(self, params: ControlParams, mass: float, inertia: vm.Vec):
        self.c, self.m, self.j = params, mass, inertia
        self.vel_int: vm.Vec = (0.0, 0.0, 0.0)
        self.rate_int: vm.Vec = (0.0, 0.0, 0.0)

    def reset(self) -> None:
        self.vel_int = (0.0, 0.0, 0.0)
        self.rate_int = (0.0, 0.0, 0.0)

    def velocity_from_position(self, est: EstimatedState, p_sp: vm.Vec) -> vm.Vec:
        c = self.c
        v = vm.scale(vm.sub(p_sp, est.p), c.pos_kp)
        h = vm.clip_norm((v[0], v[1], 0.0), c.max_horiz_speed)
        return (h[0], h[1], vm.clip(v[2], -c.max_climb, c.max_descent))

    def update(self, est: EstimatedState, v_sp: vm.Vec | None, yaw_sp: float, dt: float,
               horizontal_hold_level: bool = False) -> ControlOutput:
        """v_sp is the NED velocity request (None = hold altitude, level attitude).
        horizontal_hold_level: no valid horizontal velocity, so command zero tilt."""
        c = self.c
        _, _, yaw = vm.q_to_euler(est.q)
        obstacle_limited = False
        if v_sp is None:
            v_sp = (0.0, 0.0, 0.0)
        if c.obstacle_sensors_fitted:
            v_sp, obstacle_limited = limit_velocity_for_obstacles(v_sp, yaw, est.obstacles, est.obstacles_valid, c)
        h = vm.clip_norm((v_sp[0], v_sp[1], 0.0), c.max_horiz_speed)
        v_sp = (h[0], h[1], vm.clip(v_sp[2], -c.max_climb, c.max_descent))

        # Velocity -> acceleration (NED).
        err = vm.sub(v_sp, est.v)
        if horizontal_hold_level:
            err = (0.0, 0.0, err[2])
        self.vel_int = vm.add(self.vel_int, vm.scale(err, dt))
        self.vel_int = (vm.clip(self.vel_int[0], -2.0, 2.0), vm.clip(self.vel_int[1], -2.0, 2.0), vm.clip(self.vel_int[2], -3.0, 3.0))
        ax = c.vel_kp * err[0] + c.vel_ki * self.vel_int[0]
        ay = c.vel_kp * err[1] + c.vel_ki * self.vel_int[1]
        az = c.vz_kp * err[2] + c.vz_ki * self.vel_int[2]
        ah = vm.clip_norm((ax, ay, 0.0), c.max_horiz_acc)

        # Acceleration -> desired thrust vector (world), with tilt limit.
        f = (self.m * ah[0], self.m * ah[1], self.m * (az - G))   # force the rotors must supply
        fz = min(f[2], -0.2 * self.m * G)                           # always some upward thrust
        fh = math.hypot(f[0], f[1])
        max_h = -fz * math.tan(c.max_tilt)
        tilt_limited = fh > max_h
        if tilt_limited:
            f = (f[0] * max_h / fh, f[1] * max_h / fh, fz)
        else:
            f = (f[0], f[1], fz)
        z_body_des = vm.normalize(vm.scale(f, -1.0))               # body z points opposite thrust

        # Desired attitude: tilt to z_body_des, then yaw.
        q_yaw = vm.q_from_euler(0.0, 0.0, yaw_sp)
        z_in_yaw = vm.q_rotate_inv(q_yaw, z_body_des)
        q_tilt = vm.q_from_two_vectors((0.0, 0.0, 1.0), z_in_yaw)
        q_sp = vm.q_mul(q_yaw, q_tilt)

        # Collective: project required force on the current body thrust axis.
        z_body = vm.q_rotate(est.q, (0.0, 0.0, 1.0))
        thrust = max(0.0, -vm.dot(f, z_body))

        # Attitude -> rate, tilt first: roll/pitch rates come from the shortest rotation that
        # brings the body z axis onto the desired one, so a large heading error (for example a
        # hex spinning after a motor loss) does not weaken the levelling. Yaw uses the full error.
        q_red = vm.q_mul(vm.q_from_two_vectors(z_body, z_body_des), est.q)
        qr = vm.q_mul(vm.q_conj(est.q), q_red)
        sr = 1.0 if qr[0] >= 0.0 else -1.0
        qe = vm.q_mul(vm.q_conj(est.q), q_sp)
        sgn = 1.0 if qe[0] >= 0.0 else -1.0
        w_sp = (2.0 * c.att_kp * sr * qr[1], 2.0 * c.att_kp * sr * qr[2], 2.0 * c.att_kp * sgn * qe[3])
        w_sp = (vm.clip(w_sp[0], -c.max_rate, c.max_rate), vm.clip(w_sp[1], -c.max_rate, c.max_rate),
                vm.clip(w_sp[2], -c.max_yaw_rate, c.max_yaw_rate))

        # Rate -> torque.
        e = vm.sub(w_sp, est.w)
        self.rate_int = vm.add(self.rate_int, vm.scale(e, dt))
        self.rate_int = tuple(vm.clip(r, -0.5, 0.5) for r in self.rate_int)  # type: ignore[assignment]
        tau = tuple(self.j[i] * (c.rate_kp * e[i] + c.rate_ki * self.rate_int[i]) for i in range(3))
        return ControlOutput(thrust, tau, tilt_limited, obstacle_limited)  # type: ignore[arg-type]
