"""Flight mode manager and setpoint governance for the PL flight controller (ADR 0010).

Operator, ground-station and mission inputs are setpoint *requests*. Each one is accepted,
constrained to the configured envelope, or rejected with a reason (FSCP-F-002, F-003,
SYS-009). Faults select a defined per-class response (FSCP-S-003, F-013):

| condition                         | response                                        |
|-----------------------------------|-------------------------------------------------|
| radar/obstacle picture invalid    | keep flying, horizontal speed capped            |
| GNSS invalid                      | HOLD_LEVEL: hold altitude, level attitude; LAND  |
|                                   | if it persists past gnss_hold_timeout            |
| range and baro invalid (GNSS ok)  | LAND on GNSS height                             |
| all altitude sources invalid      | LAND on inertial estimate; disarm after the     |
|                                   | time to descend from the last known height      |
| one IMU invalid                   | continue on the remaining IMU                   |
| all IMUs invalid                  | MOTORS_OFF: not recoverable (S-011 limit)        |
| motor failure, layout still full  | reconfigure mixer, LAND                         |
| motor failure, layout not full    | keep best-effort mixing, LAND (S-011 limit)      |
| layout invalid                    | cannot arm, motors off (F-011, S-008)           |
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum

from . import vecmath as vm
from .control import ControlOutput, ControlParams, Controller
from .estimator import EstimatedState, Estimator, EstimatorParams
from .mixer import LayoutError, Mixer
from .vehicle import G, SensorFrame, VehicleParams


class Mode(Enum):
    DISARMED = "disarmed"
    FLY = "fly"
    HOLD_LEVEL = "hold_level"
    LAND = "land"
    MOTORS_OFF = "motors_off"   # unrecoverable fault; outputs forced off


class Decision(Enum):
    ACCEPT = "accept"
    CONSTRAIN = "constrain"
    REJECT = "reject"


@dataclass(frozen=True)
class SetpointRequest:
    """kind is "position" (NED metres) or "velocity" (NED m/s); yaw in radians."""
    kind: str
    target: vm.Vec
    yaw: float
    t: float


@dataclass(frozen=True)
class Envelope:
    max_altitude: float = 50.0          # m above home
    geofence_radius: float = 100.0      # m from home, horizontal
    max_horiz_speed: float = 6.0
    max_climb: float = 2.5
    max_descent: float = 1.5
    max_request_age: float = 0.5        # s
    land_speed: float = 0.7
    gnss_hold_timeout: float = 20.0


@dataclass
class ManagerStatus:
    mode: Mode
    reason: str
    last_decision: Decision | None
    last_decision_reason: str
    control: ControlOutput | None
    estimate: EstimatedState
    mixer_saturated: bool = False
    events: list[str] = field(default_factory=list)


class FlightManager:
    def __init__(self, vehicle: VehicleParams, control: ControlParams = ControlParams(),
                 est: EstimatorParams = EstimatorParams(), envelope: Envelope = Envelope(),
                 layout_register: tuple | None = None):
        self.vp, self.env = vehicle, envelope
        self.est = Estimator(est)
        self.ctrl = Controller(control, vehicle.mass, vehicle.inertia)
        layout, count = layout_register or (vehicle.layout, vehicle.motor_count)
        self.disabled: frozenset[int] = frozenset()
        self.mode, self.reason = Mode.DISARMED, "power_on"
        self.events: list[str] = []
        try:
            self.mixer: Mixer | None = Mixer(layout, vehicle.arm, vehicle.k_m, vehicle.t_max, count)
        except LayoutError as exc:
            self.mixer = None
            self.reason = f"layout_invalid: {exc}"
        self.active: SetpointRequest | None = None
        self.pending: list[SetpointRequest] = []
        self.decisions: list[tuple[float, Decision, str]] = []
        self.last_decision: Decision | None = None
        self.last_decision_reason = ""
        self.hold_p: vm.Vec = (0.0, 0.0, 0.0)
        self.hold_yaw = 0.0
        self.gnss_lost_since: float | None = None
        self.landed_timer = 0.0
        self.last_alt = 0.0
        self.alt_lost_at: float | None = None
        self.t = 0.0
        self.motor_count = len(self.mixer.motors) if self.mixer else vehicle.motor_count

    # ------------------------------------------------------------------ commands
    def arm(self) -> bool:
        x = self.est.x
        if self.mixer is None or self.mode is not Mode.DISARMED or not x.attitude_valid:
            self._event(f"arm refused ({'layout invalid' if self.mixer is None else self.mode.value})")
            return False
        self.mode, self.reason = Mode.FLY, "armed"
        self.hold_p, self.hold_yaw = x.p, vm.q_to_euler(x.q)[2]
        self.ctrl.reset()
        self._event("armed")
        return True

    def request(self, r: SetpointRequest) -> None:
        """Queue a request; it is evaluated at the start of the next control cycle."""
        self.pending.append(r)

    def _take_requests(self) -> None:
        for r in self.pending:
            decision, reason, accepted = self._evaluate(r)
            self.last_decision, self.last_decision_reason = decision, reason
            self.decisions.append((self.t, decision, reason))
            if accepted is not None:
                self.active = accepted
        self.pending.clear()

    def report_motor_failure(self, index: int) -> None:
        if self.mixer is None:
            return
        self.disabled = self.disabled | {index}
        try:
            self.mixer = Mixer(self.mixer.layout, self.vp.arm, self.vp.k_m, self.vp.t_max,
                               self.motor_count, self.disabled)
            self._event(f"motor {index} failed: mixer reconfigured")
        except LayoutError:
            self._event(f"motor {index} failed: layout cannot reconfigure (S-011 limit)")
        if self.mode in (Mode.FLY, Mode.HOLD_LEVEL):
            self._set_mode(Mode.LAND, f"motor_{index}_failed")

    # ------------------------------------------------------------------ evaluation
    def _evaluate(self, r: SetpointRequest) -> tuple[Decision, str, SetpointRequest | None]:
        e = self.env
        vals = (*r.target, r.yaw, r.t)
        if r.kind not in ("position", "velocity") or not all(math.isfinite(v) for v in vals):
            return Decision.REJECT, "malformed", None
        if r.t > self.t + 1e-6:
            return Decision.REJECT, "timestamp_in_future", None
        if self.t - r.t > e.max_request_age:
            return Decision.REJECT, "stale", None
        x, y, z = r.target
        reasons = []
        if r.kind == "position":
            h = math.hypot(x, y)
            if h > e.geofence_radius:
                x, y = x * e.geofence_radius / h, y * e.geofence_radius / h
                reasons.append("geofence")
            if -z > e.max_altitude:
                z = -e.max_altitude
                reasons.append("altitude_ceiling")
            if z > 0.0:
                z = 0.0
                reasons.append("below_ground")
        else:
            h = math.hypot(x, y)
            if h > e.max_horiz_speed:
                x, y = x * e.max_horiz_speed / h, y * e.max_horiz_speed / h
                reasons.append("speed")
            zc = vm.clip(z, -e.max_climb, e.max_descent)
            if zc != z:
                z = zc
                reasons.append("climb_rate")
        out = SetpointRequest(r.kind, (x, y, z), r.yaw, r.t)
        if reasons:
            return Decision.CONSTRAIN, "+".join(reasons), out
        return Decision.ACCEPT, "within_envelope", out

    # ------------------------------------------------------------------ cycle
    def step(self, frame: SensorFrame, dt: float) -> tuple[list[float], ManagerStatus]:
        self.t = frame.t
        x = self.est.update(frame)
        self._take_requests()
        off = [0.0] * self.motor_count

        if self.mode in (Mode.DISARMED, Mode.MOTORS_OFF) or self.mixer is None:
            return off, self._status(None)
        if not x.attitude_valid:
            self._set_mode(Mode.MOTORS_OFF, "no_inertial_data")
            return off, self._status(None)

        # Per-fault-class mode transitions.
        if x.altitude_source not in ("range", "baro") and self.mode is not Mode.LAND:
            self._set_mode(Mode.LAND, "primary_altitude_invalid")
        if x.altitude_valid:
            self.last_alt, self.alt_lost_at = -x.p[2], None
        elif self.alt_lost_at is None:
            self.alt_lost_at = frame.t
        if not x.position_valid:
            if self.gnss_lost_since is None:
                self.gnss_lost_since = frame.t
            if self.mode is Mode.FLY:
                self._set_mode(Mode.HOLD_LEVEL, "gnss_invalid")
            elif self.mode is Mode.HOLD_LEVEL and frame.t - self.gnss_lost_since > self.env.gnss_hold_timeout:
                self._set_mode(Mode.LAND, "gnss_hold_timeout")
        else:
            self.gnss_lost_since = None
            if self.mode is Mode.HOLD_LEVEL:
                self.hold_p = x.p
                self._set_mode(Mode.FLY, "gnss_recovered")

        # Stale active request: fall back to holding position (request governance, SYS-009).
        if self.active is not None and frame.t - self.active.t > self.env.max_request_age and self.mode is Mode.FLY:
            self.hold_p, self.hold_yaw = x.p, self.active.yaw
            self.active = None
            self._event("request stale: holding position")

        level = not x.position_valid
        yaw_sp = self.active.yaw if self.active else self.hold_yaw
        if self.mode is Mode.LAND:
            v_sp = (0.0, 0.0, self.env.land_speed)
            if x.position_valid:
                hv = self.ctrl.velocity_from_position(x, (self.hold_p[0], self.hold_p[1], x.p[2]))
                v_sp = (hv[0], hv[1], self.env.land_speed)
        elif self.mode is Mode.HOLD_LEVEL:
            alt_hold = self.ctrl.velocity_from_position(x, (x.p[0], x.p[1], self.hold_p[2]))
            v_sp = (0.0, 0.0, alt_hold[2])
            if self.active and self.active.kind == "velocity":
                v_sp = (0.0, 0.0, self.active.target[2])
        elif self.active is None:
            v_sp = self.ctrl.velocity_from_position(x, self.hold_p)
        elif self.active.kind == "position":
            v_sp = self.ctrl.velocity_from_position(x, self.active.target)
            self.hold_p = self.active.target
        else:
            v_sp = self.active.target
            self.hold_p = x.p

        out = self.ctrl.update(x, v_sp, yaw_sp, dt, horizontal_hold_level=level)
        mix = self.mixer.mix(out.thrust, *out.torque)

        if self.mode is Mode.LAND:
            hover = self.vp.mass * G
            settled = abs(x.v[2]) < 0.25 and out.thrust < 0.8 * hover
            low = x.altitude_valid and -x.p[2] < 0.2
            self.landed_timer = self.landed_timer + dt if (settled and low) else 0.0
            blind_done = (self.alt_lost_at is not None and
                          frame.t - self.alt_lost_at > self.last_alt / self.env.land_speed + 5.0)
            if self.landed_timer > 1.0 or blind_done:
                self._set_mode(Mode.DISARMED, "landed")
                return off, self._status(out, mix.saturated)
        return mix.thrusts, self._status(out, mix.saturated)

    # ------------------------------------------------------------------ helpers
    def _set_mode(self, mode: Mode, reason: str) -> None:
        if mode is not self.mode:
            self._event(f"{self.mode.value} -> {mode.value} ({reason})")
            self.mode, self.reason = mode, reason
            if mode in (Mode.LAND, Mode.HOLD_LEVEL):
                self.hold_p = self.est.x.p if mode is Mode.LAND else (self.est.x.p[0], self.est.x.p[1], self.est.x.p[2])

    def _event(self, text: str) -> None:
        self.events.append(f"{self.t:8.3f}s {text}")

    def _status(self, out: ControlOutput | None, sat: bool = False) -> ManagerStatus:
        return ManagerStatus(self.mode, self.reason, self.last_decision, self.last_decision_reason,
                             out, self.est.x, sat, self.events)
