"""Rigid-body multirotor simulator and sensor models for exercising the reference controller.

World frame NED (z down, ground at z = 0); body frame FRD. Illustrative parameters only.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from . import vecmath as vm
from .mixer import Layout, layout_motors

G = 9.80665


@dataclass(frozen=True)
class VehicleParams:
    """Example simulation vehicle. Not derived from or validated against any real airframe."""
    layout: Layout = Layout.OCTO_X
    motor_count: int = 8
    mass: float = 2.0             # kg
    arm: float = 0.30             # m
    inertia: vm.Vec = (0.030, 0.030, 0.055)  # kg m^2, principal axes
    t_max: float = 10.0           # N per motor
    k_m: float = 0.016            # yaw torque per newton of thrust [m]
    motor_tau: float = 0.025      # s, first-order motor response
    drag: float = 0.25            # N per (m/s), linear body drag
    # Real thrust per commanded newton, per motor (e.g. a lower coaxial rotor in the upper
    # rotor's wake). The controller does NOT know this; it must cope. None = all 1.0.
    thrust_eff: tuple | None = None
    # What the flight controller is configured to believe for thrust_eff (mixer table input).
    eff_config: tuple | None = None
    # Battery current per motor at full commanded thrust, A (current ~ (thrust fraction)^1.5).
    motor_current_full_a: float = 25.0
    # Separate packs: pack number -> motors it feeds. None = packs share one bus.
    pack_motors: dict | None = None


@dataclass
class VehicleState:
    p: vm.Vec = (0.0, 0.0, 0.0)
    v: vm.Vec = (0.0, 0.0, 0.0)
    q: vm.Quat = (1.0, 0.0, 0.0, 0.0)
    w: vm.Vec = (0.0, 0.0, 0.0)
    thrusts: list[float] = field(default_factory=list)
    on_ground: bool = True
    specific_force_body: vm.Vec = (0.0, 0.0, -G)


@dataclass(frozen=True)
class Cylinder:
    """Vertical obstacle (pole, tree trunk, building corner) at (x, y) with a radius."""
    x: float
    y: float
    radius: float


class Vehicle:
    def __init__(self, params: VehicleParams, state: VehicleState | None = None,
                 failed_motors: frozenset[int] = frozenset()):
        self.p = params
        self.motors = layout_motors(params.layout, params.arm)
        self.s = state or VehicleState()
        if not self.s.thrusts:
            self.s.thrusts = [0.0] * len(self.motors)
        self.failed = failed_motors
        self.wind: vm.Vec = (0.0, 0.0, 0.0)  # external force disturbance [N], world

    def step(self, commands: list[float], dt: float) -> None:
        s, p = self.s, self.p
        a_m = dt / (p.motor_tau + dt)
        for i, cmd in enumerate(commands):
            target = 0.0 if i in self.failed else vm.clip(cmd, 0.0, p.t_max)
            s.thrusts[i] += a_m * (target - s.thrusts[i])
        eff = list(p.thrust_eff or (1.0,) * len(s.thrusts))
        if p.layout is Layout.COAX_X8:          # a lower rotor leaves the wake when the top one stops
            for top in range(4):
                if top in self.failed:
                    eff[top + 4] = 1.0
        real = [t * e for t, e in zip(s.thrusts, eff)]
        total = sum(real)
        roll = sum(-m.y * t for m, t in zip(self.motors, real))
        pitch = sum(m.x * t for m, t in zip(self.motors, real))
        yaw = sum(m.spin * p.k_m * t for m, t in zip(self.motors, real))

        thrust_world = vm.q_rotate(s.q, (0.0, 0.0, -total))
        drag = vm.scale(s.v, -p.drag)
        f_nongrav = vm.add(vm.add(thrust_world, drag), self.wind)
        acc = vm.add(vm.scale(f_nongrav, 1.0 / p.mass), (0.0, 0.0, G))

        jx, jy, jz = p.inertia
        w = s.w
        jw = (jx * w[0], jy * w[1], jz * w[2])
        gyro = vm.cross(w, jw)
        wdot = ((roll - gyro[0]) / jx, (pitch - gyro[1]) / jy, (yaw - gyro[2]) / jz)

        if s.on_ground and acc[2] >= 0.0:
            # Resting on the ground: the ground supplies the normal force; no motion.
            s.v, s.w = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
            s.specific_force_body = vm.q_rotate_inv(s.q, (0.0, 0.0, -G))
            return
        s.on_ground = False
        s.v = vm.add(s.v, vm.scale(acc, dt))
        s.p = vm.add(s.p, vm.scale(s.v, dt))
        s.w = vm.add(w, vm.scale(wdot, dt))
        s.q = vm.q_integrate(s.q, s.w, dt)
        s.specific_force_body = vm.q_rotate_inv(s.q, vm.scale(f_nongrav, 1.0 / p.mass))
        if s.p[2] >= 0.0:  # touchdown
            s.p = (s.p[0], s.p[1], 0.0)
            s.on_ground = True
            s.v, s.w = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
            r, pt, y = vm.q_to_euler(s.q)
            s.q = vm.q_from_euler(0.0, 0.0, y)


@dataclass
class SensorFrame:
    """One cycle of sensor data as the PL front ends would deliver it. None = no new sample."""
    t: float
    imu: list[tuple[vm.Vec, vm.Vec] | None]       # per IMU: (gyro rad/s, accel m/s^2 specific force)
    baro_alt: float | None
    gnss: tuple[vm.Vec, vm.Vec] | None            # (position NED, velocity NED)
    range_down: float | None
    obstacles: list[float | None] | None          # new radar frame: per-sector distance [m] (None = clear); None = no frame


class Sensors:
    """Noisy sensor models with deterministic seeding and per-sensor fault switches."""

    def __init__(self, seed: int = 1, imu_count: int = 2, sectors: int = 8,
                 radar_range: float = 30.0, gnss_rate_hz: float = 10.0, baro_rate_hz: float = 50.0,
                 radar_rate_hz: float = 20.0):
        self.rng = random.Random(seed)
        self.imu_count, self.sectors, self.radar_range = imu_count, sectors, radar_range
        self.gyro_bias = [(self.rng.gauss(0, 0.01), self.rng.gauss(0, 0.01), self.rng.gauss(0, 0.01)) for _ in range(imu_count)]
        self.periods = {"gnss": 1.0 / gnss_rate_hz, "baro": 1.0 / baro_rate_hz, "radar": 1.0 / radar_rate_hz}
        self.next_due = {k: 0.0 for k in self.periods}
        self.failed: set[str] = set()   # e.g. {"imu0", "gnss", "baro", "radar"}
        self.obstacles: list[Cylinder] = []

    def _due(self, name: str, t: float) -> bool:
        if t + 1e-9 >= self.next_due[name]:
            self.next_due[name] += self.periods[name]
            return True
        return False

    def read(self, t: float, s: VehicleState) -> SensorFrame:
        g = self.rng.gauss
        imu = []
        for k in range(self.imu_count):
            if f"imu{k}" in self.failed:
                imu.append(None)
                continue
            b = self.gyro_bias[k]
            gyro = (s.w[0] + b[0] + g(0, 0.003), s.w[1] + b[1] + g(0, 0.003), s.w[2] + b[2] + g(0, 0.003))
            f = s.specific_force_body
            acc = (f[0] + g(0, 0.05), f[1] + g(0, 0.05), f[2] + g(0, 0.05))
            imu.append((gyro, acc))
        baro = None
        if self._due("baro", t) and "baro" not in self.failed:
            baro = -s.p[2] + g(0, 0.05)
        gnss = None
        if self._due("gnss", t) and "gnss" not in self.failed:
            gnss = ((s.p[0] + g(0, 0.05), s.p[1] + g(0, 0.05), s.p[2] + g(0, 0.1)),
                    (s.v[0] + g(0, 0.03), s.v[1] + g(0, 0.03), s.v[2] + g(0, 0.05)))
        rng_down = None
        if "range" not in self.failed:
            r, pt, _ = vm.q_to_euler(s.q)
            c = math.cos(r) * math.cos(pt)
            alt = -s.p[2]
            rng_down = alt / c + g(0, 0.01) if c > 0.5 and alt < 8.0 else None
        obst = None
        if self._due("radar", t) and "radar" not in self.failed:
            obst = self._radar(s)
        return SensorFrame(t, imu, baro, gnss, rng_down, obst)

    def _radar(self, s: VehicleState) -> list[float | None]:
        """Nearest obstacle distance per horizontal sector, sectors fixed to the vehicle heading."""
        _, _, yaw = vm.q_to_euler(s.q)
        half = math.pi / self.sectors
        out: list[float | None] = []
        for k in range(self.sectors):
            centre = yaw + 2.0 * math.pi * k / self.sectors
            best = None
            for c in self.obstacles:
                dx, dy = c.x - s.p[0], c.y - s.p[1]
                dist = math.hypot(dx, dy) - c.radius
                if dist > self.radar_range:
                    continue
                bearing = math.atan2(dy, dx)
                diff = (bearing - centre + math.pi) % (2.0 * math.pi) - math.pi
                width = math.asin(min(1.0, c.radius / max(math.hypot(dx, dy), 1e-6)))
                if abs(diff) <= half + width:
                    d = max(0.0, dist) + self.rng.gauss(0, 0.05)
                    best = d if best is None else min(best, d)
            out.append(best)
        return out


# Subscale vehicle presets (owner, 2026-12-22: support 4, 6 or 8 motors; ADR 0013).
# Sizing-thread ESTIMATES, not measured: T-Motor MN5008 KV400 on 6S, 17x5.8 props (4 and 6
# motors) or 15x5 (8 motors). t_max is the throttle-limited thrust: the bench full-throttle
# thrust scaled by (rpm limit / full rpm)^2, with the maker's best-efficiency rpm limit of
# 6,000 (17 in) or 7,000 (15 in). k_m = full-throttle torque / thrust. motor_tau is a
# placeholder (sweep 0.03 to 0.10 s).
_G = 9.80665
_T17 = 3.98 * _G * (6000 / 6860) ** 2      # about 29.9 N
_T15 = 3.03 * _G * (7000 / 7502) ** 2      # about 25.9 N
SUBSCALE_PRESETS = {
    4: VehicleParams(layout=Layout.QUAD_X, motor_count=4, mass=5.5, arm=0.48,
                     inertia=(0.16, 0.16, 0.27), t_max=_T17, k_m=0.78 / (3.98 * _G), motor_tau=0.05, drag=0.6),
    6: VehicleParams(layout=Layout.HEX_X, motor_count=6, mass=6.25, arm=0.48,
                     inertia=(0.21, 0.21, 0.37), t_max=_T17, k_m=0.78 / (3.98 * _G), motor_tau=0.05, drag=0.7),
    8: VehicleParams(layout=Layout.OCTO_X, motor_count=8, mass=8.65, arm=0.525,
                     inertia=(0.31, 0.31, 0.57), t_max=_T15, k_m=0.55 / (3.03 * _G), motor_tau=0.05, drag=0.9),
}
# Throttle limit per layout as a fraction of full-throttle thrust, for the ESC output stage.
SUBSCALE_THROTTLE_LIMIT = {4: (6000 / 6860) ** 2, 6: (6000 / 6860) ** 2, 8: (7000 / 7502) ** 2}

# First build (owner, 2026-12-22): printed frame with 1 inch aluminium arms, motor radius 0.529 m
# (frame.py RM), Tarot 5008 340KV, 15x5.5 props, two 6S 10 Ah packs, MicoAir 55A AM32 4-in-1 ESCs.
# Sizing-thread ESTIMATES: 8.9 kg, about 2.2 kg max thrust per motor (thrust/weight about 2.0).
# Inertia is a point-mass estimate from the frame files: about 0.23 kg per motor station at
# 0.529 m, 92 g arms, 6.3 kg centre body. Arm bending mode about 37 Hz (frame README), well
# above the 18 rad/s rate loop. k_m and motor_tau are placeholders.
FIRST_BUILD_8 = VehicleParams(layout=Layout.OCTO_X, motor_count=8, mass=8.9, arm=0.529,
                              inertia=(0.34, 0.34, 0.66), t_max=2.2 * _G, k_m=0.018,
                              motor_tau=0.06, drag=0.9)

# Owner, 2026-12-22: first build as 8 motors stacked top and bottom on 4 arms (coaxial X8,
# mixer layout COAX_X8: motors 0-3 top at 45/135/225/315 deg, 4-7 bottom under them, each
# pair counter-rotating). Sizing-thread ESTIMATES: 8.5 kg, 17x5.5 props, motors 0.40 m from the
# centre (frame thread: 0.410 m; props 110 mm apart = 0.25 D), 3.0 kg full thrust per isolated motor (untested). Lower rotors give 70 % of commanded
# thrust in the upper wake (from published coaxial tests, eprints.soton.ac.uk/401416; sweep
# 65-80 %), unknown to the controller. Inertia scaled from the printed-frame estimate.
FIRST_BUILD_COAX = VehicleParams(layout=Layout.COAX_X8, motor_count=8, mass=8.5, arm=0.41,
                                 inertia=(0.18, 0.18, 0.32), t_max=3.0 * _G, k_m=0.018,
                                 motor_tau=0.06, drag=0.9,
                                 thrust_eff=(1.0, 1.0, 1.0, 1.0, 0.7, 0.7, 0.7, 0.7),
                                 eff_config=(1.0, 1.0, 1.0, 1.0, 0.7, 0.7, 0.7, 0.7),
                                 pack_motors={1: (0, 1, 2, 3), 2: (4, 5, 6, 7)})

# Owner, 2026-12-22 (later): first build is 6 motors on 6 arms (HEX_X: motors at 30 + 60k deg,
# alternating spin, M0 at 30 deg right of the nose). Sizing-thread working numbers: 8.2 kg,
# motors 0.50 m from the centre, 17x5.5 props, 3.0 kg full thrust per motor (assumed). Packs
# joined on one bus (pack_motors None), so losing a pack keeps all six motors with the
# single-pack current cap.
FIRST_BUILD_HEX = VehicleParams(layout=Layout.HEX_X, motor_count=6, mass=8.2, arm=0.50,
                                inertia=(0.28, 0.28, 0.52), t_max=3.0 * _G, k_m=0.018,
                                motor_tau=0.06, drag=0.9)
