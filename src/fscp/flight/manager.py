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
| RC link lost (owner, 2026-12-22)  | keep flying the loaded mission; take the link   |
|                                   | back if it returns; at mission end with no link |
|                                   | RETURN home and land (F-015). Manual flight     |
|                                   | with no mission: RETURN                          |
| battery below return reserve      | RETURN (overrides mission, link or not; S-013)  |
| battery below land reserve        | LAND where it is (S-013)                        |
| outside geofence (wind, drift)    | RETURN (S-013)                                  |
| RC kill received                  | MOTORS_OFF (the cut itself is in hardware)      |
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum

from . import vecmath as vm
from .control import ControlOutput, ControlParams, Controller
from .estimator import EstimatedState, Estimator, EstimatorParams
from .terrain import TerrainError, TerrainMap
from .mixer import Layout, LayoutError, Mixer
from .vehicle import G, SensorFrame, VehicleParams


class Mode(Enum):
    DISARMED = "disarmed"
    FLY = "fly"
    HOLD_LEVEL = "hold_level"
    LAND = "land"
    MOTORS_OFF = "motors_off"   # unrecoverable fault or RC kill; outputs forced off
    MISSION = "mission"         # flying the loaded, locked mission (F-015)
    RETURN = "return"           # return home at return altitude, then LAND (F-015, S-013)


class BatteryState(Enum):
    """Low-battery state for telemetry, worst first reached this flight (S-013). Values are the
    wire codes in the state frame (telemetry.py)."""
    OK = 0
    LOW = 1          # within 10 points of the return trigger: warning only
    RETURN = 2       # heading home on the battery reserve
    LAND = 3         # below the land threshold: landing where it is
    PACK_LOST = 4    # a pack dropped out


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
    max_altitude: float = 121.92        # m above home = 400 ft (owner, 2026-12-22). Raised only by a
                                        # loaded, unexpired waiver (load_waiver).
    geofence_radius: float = 100.0      # m from home, horizontal
    max_horiz_speed: float = 6.0
    max_climb: float = 2.5
    max_descent: float = 1.5
    max_request_age: float = 0.5        # s
    land_speed: float = 0.7
    gnss_hold_timeout: float = 20.0
    rc_timeout: float = 1.0             # s without a valid RC frame = link lost
    return_alt: float = 15.0            # m, minimum altitude for the return leg
    wp_radius: float = 0.7              # m, waypoint reached
    max_waypoints: int = 64             # mission table size in the PL
    battery_reserve: float = 0.20       # fraction left on landing at home after a return
    battery_land: float = 0.10          # below this, land where it is
    cruise_speed: float = 5.0           # m/s, mission and return legs
    max_flight_time: float = 1800.0     # s; a waiver must stay valid this long past arming
    terrain_lookahead: float = 10.0     # s of horizontal travel the terrain ceiling looks ahead
    single_pack_current_a: float = 110.0  # total battery current limit with one pack left (10 Ah pack: 120 A cont.)


@dataclass(frozen=True)
class Waypoint:
    """Mission waypoint, NED metres relative to home; hold = seconds to wait on arrival."""
    p: vm.Vec
    yaw: float = 0.0
    hold: float = 0.0


@dataclass(frozen=True)
class Waiver:
    """FAA waiver entered in the app (owner, 2026-12-22). Only the ceiling and validity window
    affect flight; the rest is kept so the app can show it if anyone asks."""
    number: str
    ceiling_m: float          # authorised maximum height above home
    valid_from: int           # UTC, seconds since 1970
    valid_to: int
    holder: str = ""
    area: str = ""            # operating area as written in the waiver


@dataclass
class ManagerStatus:
    mode: Mode
    reason: str
    last_decision: Decision | None
    last_decision_reason: str
    control: ControlOutput | None
    estimate: EstimatedState
    mixer_saturated: bool = False
    obstacle_sensors_fitted: bool = True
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
            self.mixer: Mixer | None = Mixer(layout, vehicle.arm, vehicle.k_m, vehicle.t_max, count,
                                             eff=vehicle.eff_config)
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
        self.mission: tuple[Waypoint, ...] = ()
        self.wp_index = 0
        self.wp_arrived_at: float | None = None
        self.mission_done = False
        self.last_rc_t: dict[int, float] = {}      # link 1 = primary rc_rx, 2 = 915 MHz backup rc2_rx
        self.takeover2 = False
        self.active_link = 0
        self.link_was_ok = False
        self.battery = 1.0
        self.battery_hist: list[tuple[float, float]] = []
        self.return_phase = ""
        self.waiver: Waiver | None = None
        self.utc_now: int | None = None
        self._flight_ceiling = envelope.max_altitude   # fixed at arming for the whole flight
        self.terrain: TerrainMap | None = None
        self.terrain_status = "absent"                 # absent / loaded / refused:<reason>
        self.return_slow = False
        self.t_cap = vehicle.t_max           # per-motor thrust cap (lowered on single-pack operation)
        self.packs_ok = 2
        self.pack_charge: dict[int, float] = {}
        self.pack_volts: dict[int, float] = {}       # INA228 bus voltage per pack [V]
        self.pack_amps: dict[int, float] = {}        # INA228 current per pack [A], + = discharging
        self.last_saturated = False
        self.home: tuple[float, float, float] | None = None   # lat, lon [deg], altitude MSL [m]
        self.battery_state = BatteryState.OK         # latched worst state this flight (telemetry)

    # ------------------------------------------------------------------ commands
    def link_up(self, link: int) -> bool:
        t = self.last_rc_t.get(link)
        return t is not None and self.t - t <= self.env.rc_timeout

    def link_ok(self) -> bool:
        """Some pilot link is up. F-015 link-loss behaviour starts only when BOTH links are lost."""
        return self.link_up(1) or self.link_up(2)

    def _select_link(self) -> int:
        """Primary has priority while healthy; the backup takes control when the primary is lost or
        when the backup pilot sets the take-over switch on its own channel."""
        if self.link_up(2) and (self.takeover2 or not self.link_up(1)):
            return 2
        return 1 if self.link_up(1) else 0

    def rc_frame(self, t: float, kill: bool = False, link: int = 1, takeover: bool = False) -> None:
        """A valid CRSF frame from a pilot receiver (link 1 = rc_rx, link 2 = rc2_rx backup).
        kill = that pilot's kill switch is on: the hardware kill stage cuts the motors and the PL
        follows to MOTORS_OFF. takeover is read only from the backup link."""
        self.last_rc_t[link] = t
        if link == 2:
            self.takeover2 = takeover
        if kill and self.mode not in (Mode.DISARMED, Mode.MOTORS_OFF):
            self._set_mode(Mode.MOTORS_OFF, "rc_kill")

    def battery_update(self, fraction: float, pack: int | None = None) -> None:
        """Remaining charge. With separate packs (pack = 1 or 2), decisions use the LOWEST pack,
        since one can fail or run down first."""
        if pack is not None:
            self.pack_charge[pack] = fraction
            fraction = min(self.pack_charge.values())
        self.battery = fraction
        self.battery_hist.append((self.t, fraction))
        self.battery_hist = [h for h in self.battery_hist if self.t - h[0] <= 20.0]

    def set_home(self, lat_deg: float, lon_deg: float, alt_msl_m: float) -> None:
        """Home position from the GNSS fix at arming (telemetry home frame; local NED is
        relative to it). Ignored while flying, so home cannot move mid-flight."""
        if self.mode is Mode.DISARMED and all(math.isfinite(v) for v in (lat_deg, lon_deg, alt_msl_m)) \
                and abs(lat_deg) <= 90.0 and abs(lon_deg) <= 180.0:
            self.home = (lat_deg, lon_deg, alt_msl_m)

    def pack_update(self, pack: int, volts: float, amps: float, charge: float | None = None) -> None:
        """One INA228 reading for a pack (1 = 0x40, 2 = 0x44). Telemetry only, except that the
        charge, when given, feeds battery_update like any other charge estimate."""
        self.pack_volts[pack], self.pack_amps[pack] = volts, amps
        if charge is not None:
            self.battery_update(charge, pack)

    def _battery_state(self, s: "BatteryState") -> None:
        if s.value > self.battery_state.value:
            self.battery_state = s

    def load_mission(self, waypoints) -> tuple[bool, str]:
        """Load the mission table (from the A53 over AXI, before arming). The whole mission is
        rejected, never silently changed, if any waypoint breaks the envelope. Locked while armed."""
        if self.mode is not Mode.DISARMED:
            return False, "locked_while_armed"
        wps = tuple(waypoints)
        e = self.env
        if not wps or len(wps) > e.max_waypoints:
            return False, "bad_length"
        for i, w in enumerate(wps):
            if not all(math.isfinite(v) for v in (*w.p, w.yaw, w.hold)) or w.hold < 0:
                return False, f"wp{i}_malformed"
            if math.hypot(w.p[0], w.p[1]) > e.geofence_radius:
                return False, f"wp{i}_outside_geofence"
            if -w.p[2] > self.ceiling() or w.p[2] > -1.0:
                return False, f"wp{i}_altitude"
        if self.terrain is not None:
            base = self.ceiling(self.env.max_flight_time)
            prev = (0.0, 0.0, wps[0].p[2])           # vertical climb from home to the first leg
            for i, w in enumerate(wps):
                why = self._check_leg(prev, w.p, base)
                if why:
                    return False, f"wp{i}_{why}"
                prev = w.p
        self.mission, self.wp_index, self.mission_done = wps, 0, False
        self._event(f"mission loaded ({len(wps)} waypoints)")
        return True, "ok"

    def ceiling(self, through: float = 0.0) -> float:
        """Active altitude ceiling: 400 ft, or the loaded waiver's ceiling if it is valid now and
        stays valid for `through` more seconds (at arming: the maximum flight time)."""
        w = self.waiver
        if (w is not None and self.utc_now is not None
                and w.valid_from <= self.utc_now and self.utc_now + through <= w.valid_to):
            return max(self.env.max_altitude, w.ceiling_m)
        return self.env.max_altitude

    def set_utc(self, utc: int) -> None:
        """UTC time from GNSS (seconds since 1970)."""
        self.utc_now = utc

    def load_waiver(self, w: Waiver | None) -> tuple[bool, str]:
        """Load (or clear, with None) a waiver. Only while disarmed; needs GNSS UTC to check dates.
        Load the waiver before the mission, so the mission is checked against the raised ceiling."""
        if self.mode is not Mode.DISARMED:
            return False, "locked_while_armed"
        if w is None:
            self.waiver = None
            return True, "cleared"
        if not w.number.strip() or not math.isfinite(w.ceiling_m) or w.ceiling_m <= 0 or w.valid_to < w.valid_from:
            return False, "malformed"
        if self.utc_now is None:
            return False, "no_utc_time"
        if not w.valid_from <= self.utc_now <= w.valid_to:
            return False, "not_valid_now"
        self.waiver = w
        self._event(f"waiver {w.number} loaded: ceiling {w.ceiling_m:.0f} m")
        return True, "ok"

    # ------------------------------------------------------------------ terrain (S-013)
    def load_terrain(self, blob: bytes | None, home_lat: float = 0.0, home_lon: float = 0.0) -> tuple[bool, str]:
        """Load the FSTR ground table while disarmed, before the mission. Refused whole if it is
        corrupt, or does not cover home and the whole geofence. None clears it."""
        if self.mode is not Mode.DISARMED:
            return False, "locked_while_armed"
        if blob is None:
            self.terrain, self.terrain_status = None, "absent"
            return True, "cleared"
        try:
            t = TerrainMap.parse(blob).bind_home(home_lat, home_lon)
        except TerrainError as exc:
            self.terrain, self.terrain_status = None, f"refused:{exc}"
            return False, str(exc)
        # geofence + look-ahead + 1 cell, so no lookup inside the geofence runs off the table
        need = self.env.geofence_radius + self.env.cruise_speed * self.env.terrain_lookahead + t.cell_m
        if not t.covers_circle(need):
            self.terrain, self.terrain_status = None, "refused:does_not_cover_geofence"
            return False, "does_not_cover_geofence"
        self.terrain, self.terrain_status = t, "loaded"
        self._event(f"terrain loaded ({t.rows}x{t.cols} cells of {t.cell_m:.0f} m)")
        return True, "ok"

    def ceiling_at(self, n: float, e: float, speed: float, base: float | None = None) -> float:
        """Height above home allowed here: the legal ceiling above the LOWEST ground within the
        look-ahead radius, measured against the home cell's HIGHEST ground, less the margin."""
        base = self._flight_ceiling if base is None else base
        t = self.terrain
        if t is None:
            return base
        r = max(t.cell_m, speed * self.env.terrain_lookahead)
        return base + t.lowest_within(n, e, r) - t.home_cell()[1] - t.margin_m

    def floor_at(self, n: float, e: float) -> float:
        """Minimum height above home for mission legs, "fly here" and the return: highest ground
        nearby, measured against the home cell's LOWEST ground, plus the tree clearance."""
        t = self.terrain
        if t is None:
            return 0.0
        return t.highest_within(n, e, t.cell_m) - t.home_cell()[0] + t.clearance_m

    def _check_leg(self, a, b, base: float) -> str:
        t = self.terrain
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, math.ceil(d / (0.5 * t.cell_m)))
        for k in range(n + 1):
            f = k / n
            pn, pe = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
            h = -(a[2] + (b[2] - a[2]) * f)
            fl, ce = self.floor_at(pn, pe), self.ceiling_at(pn, pe, self.env.cruise_speed, base)
            if fl > ce:
                return "terrain_floor_above_ceiling"
            if h < fl - 1e-6:
                return "below_terrain_floor"
            if h > ce + 1e-6:
                return "above_terrain_ceiling"
        return ""

    def _terrain_limits(self, x, target, speed):
        """Clamp a target's altitude to [floor, ceiling] for the current and target positions."""
        if self.terrain is None:
            return target
        fl = max(self.floor_at(x.p[0], x.p[1]), self.floor_at(target[0], target[1]))
        ce = min(self.ceiling_at(x.p[0], x.p[1], speed), self.ceiling_at(target[0], target[1], speed))
        h = vm.clip(-target[2], min(fl, ce), ce)
        return (target[0], target[1], -h)

    def start_mission(self) -> bool:
        if self.mode is not Mode.FLY or not self.mission or not self.link_ok():
            self._event("mission start refused")
            return False
        self.wp_index, self.wp_arrived_at, self.mission_done = 0, None, False
        self._set_mode(Mode.MISSION, "mission_start")
        return True

    def arm(self) -> bool:
        x = self.est.x
        if self.mixer is None or self.mode is not Mode.DISARMED or not x.attitude_valid:
            self._event(f"arm refused ({'layout invalid' if self.mixer is None else self.mode.value})")
            return False
        if self.mission and any(-w.p[2] > self.ceiling(self.env.max_flight_time) for w in self.mission):
            self._event("arm refused (mission above the ceiling: waiver missing or expired)")
            return False
        if not self.link_ok():
            self._event("arm refused (no RC link)")   # link lost before takeoff: stay on the ground
            return False
        self.mode, self.reason = Mode.FLY, "armed"
        self.battery_state = BatteryState.OK
        self._flight_ceiling = self.ceiling(self.env.max_flight_time)
        self.link_was_ok = True
        self.hold_p, self.hold_yaw = x.p, vm.q_to_euler(x.q)[2]
        self.ctrl.reset()
        self._event("armed" if self.ctrl.c.obstacle_sensors_fitted
                    else "armed: NO OBSTACLE SENSORS FITTED (configuration; no obstacle avoidance)")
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
                if self.mode in (Mode.MISSION, Mode.RETURN) and self.link_ok():
                    self.hold_p = self.est.x.p
                    self._set_mode(Mode.FLY, "pilot_takeover")
        self.pending.clear()

    def report_pack_lost(self, pack: int) -> None:
        """Separate packs (power board as of 2026-12-22): INA228 0x40 = pack 1 feeds M0-M3 (top),
        0x44 = pack 2 feeds M4-M7 (bottom). Losing a pack is losing its four motors, then LAND."""
        group = self.vp.pack_motors.get(pack) if self.vp.pack_motors else None
        if not group:
            self.report_battery_packs(self.packs_ok - 1)
            return
        self._event(f"battery pack {pack} lost: motors {sorted(group)} off")
        for i in group:
            self.report_motor_failure(i)

    def report_battery_packs(self, packs_ok: int) -> None:
        """Shared-bus packs only: with one pack left feeding every motor, cap total current at
        single_pack_current_a and LAND."""
        if packs_ok >= self.packs_ok:
            return
        self.packs_ok = packs_ok
        self._battery_state(BatteryState.PACK_LOST)
        frac = self._single_pack_cap()
        self._event(f"battery pack lost ({packs_ok} left): thrust capped at {frac:.0%} "
                    f"for {self.env.single_pack_current_a:.0f} A total")
        self._rebuild_mixer()
        if self.mode in (Mode.FLY, Mode.HOLD_LEVEL, Mode.MISSION, Mode.RETURN):
            self._set_mode(Mode.LAND, "battery_pack_lost")

    def _single_pack_cap(self) -> float:
        """Per-motor thrust fraction so that all running motors at the cap draw the limit."""
        n = max(1, self.motor_count - len(self.disabled))
        frac = min(1.0, (self.env.single_pack_current_a / (n * self.vp.motor_current_full_a)) ** (2.0 / 3.0))
        self.t_cap = self.vp.t_max * frac
        return frac

    def _rebuild_mixer(self) -> bool:
        if self.packs_ok < 2:
            self._single_pack_cap()
        try:
            self.mixer = Mixer(self.mixer.layout, self.vp.arm, self.vp.k_m, self.t_cap,
                               self.motor_count, self.disabled, eff=self._eff_now())
            return True
        except LayoutError:
            return False

    def _eff_now(self):
        """Configured efficiencies, with a coaxial lower rotor back to 1.0 once the rotor above
        it has stopped (it is no longer in that wake)."""
        eff = self.vp.eff_config
        if eff is None or self.mixer is None or self.mixer.layout is not Layout.COAX_X8:
            return eff
        eff = list(eff)
        for top in range(4):
            if top in self.disabled:
                eff[top + 4] = 1.0
        return tuple(eff)

    def report_motor_failure(self, index: int) -> None:
        if self.mixer is None:
            return
        self.disabled = self.disabled | {index}
        if self._rebuild_mixer():
            self._event(f"motor {index} failed: mixer reconfigured")
        else:
            self._event(f"motor {index} failed: layout cannot reconfigure (S-011 limit)")
        if self.mode in (Mode.FLY, Mode.HOLD_LEVEL, Mode.MISSION, Mode.RETURN):
            self._set_mode(Mode.LAND, f"motor_{index}_failed")

    # ------------------------------------------------------------------ evaluation
    def _evaluate(self, r: SetpointRequest) -> tuple[Decision, str, SetpointRequest | None]:
        e = self.env
        vals = (*r.target, r.yaw, r.t)
        if r.kind not in ("position", "velocity", "goto") or not all(math.isfinite(v) for v in vals):
            return Decision.REJECT, "malformed", None
        if r.t > self.t + 1e-6:
            return Decision.REJECT, "timestamp_in_future", None
        if self.t - r.t > e.max_request_age:
            return Decision.REJECT, "stale", None
        if not self.link_ok():
            return Decision.REJECT, "rc_link_lost", None
        x, y, z = r.target
        reasons = []
        if r.kind in ("position", "goto"):
            h = math.hypot(x, y)
            if h > e.geofence_radius:
                x, y = x * e.geofence_radius / h, y * e.geofence_radius / h
                reasons.append("geofence")
            ce = self.ceiling_at(x, y, e.cruise_speed) if self.terrain is not None else self._flight_ceiling
            if -z > ce:
                z = -ce
                reasons.append("altitude_ceiling")
            if r.kind == "goto" and self.terrain is not None and -z < min(self.floor_at(x, y), ce):
                z = -min(self.floor_at(x, y), ce)
                reasons.append("terrain_floor")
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
            if self.mode in (Mode.FLY, Mode.MISSION, Mode.RETURN):
                self._set_mode(Mode.HOLD_LEVEL, "gnss_invalid")
            elif self.mode is Mode.HOLD_LEVEL and frame.t - self.gnss_lost_since > self.env.gnss_hold_timeout:
                self._set_mode(Mode.LAND, "gnss_hold_timeout")
        else:
            self.gnss_lost_since = None
            if self.mode is Mode.HOLD_LEVEL:
                self.hold_p = x.p
                self._set_mode(Mode.FLY, "gnss_recovered")

        self._link_battery_geofence(x)

        # Stale active request: fall back to holding position (request governance, SYS-009).
        # "goto" = the ground station's "fly here": the target is latched once accepted (no repeats
        # needed); it is replaced by any newer request, e.g. stick movement.
        if (self.active is not None and self.active.kind != "goto"
                and frame.t - self.active.t > self.env.max_request_age and self.mode is Mode.FLY):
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
        elif self.mode is Mode.MISSION:
            v_sp, yaw_sp = self._mission_setpoint(x)
        elif self.mode is Mode.RETURN:
            v_sp = self._return_setpoint(x)
        elif self.mode is Mode.HOLD_LEVEL:
            alt_hold = self.ctrl.velocity_from_position(x, (x.p[0], x.p[1], self.hold_p[2]))
            v_sp = (0.0, 0.0, alt_hold[2])
            if self.active and self.active.kind == "velocity":
                v_sp = (0.0, 0.0, self.active.target[2])
        elif self.active is None:
            v_sp = self.ctrl.velocity_from_position(x, self.hold_p)
        elif self.active.kind in ("position", "goto"):
            v_sp = self._toward(x, self._terrain_limits(x, self.active.target, self.env.cruise_speed),
                                self.env.cruise_speed) if self.active.kind == "goto" \
                else self.ctrl.velocity_from_position(x, self.active.target)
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

    # ------------------------------------------------------------------ mission / return
    def _link_battery_geofence(self, x) -> None:
        ok = self.link_ok()
        sel = self._select_link()
        if sel != self.active_link and self.mode is not Mode.DISARMED and sel and self.active_link:
            self._event(f"pilot link {self.active_link} -> {sel}" + (" (backup take-over)" if sel == 2 and self.takeover2 else ""))
        self.active_link = sel
        if ok != self.link_was_ok and self.mode is not Mode.DISARMED:
            self._event("rc link restored" if ok else "rc link lost (both links)")
        self.link_was_ok = ok
        flying = self.mode in (Mode.FLY, Mode.MISSION, Mode.RETURN, Mode.HOLD_LEVEL)
        if not flying:
            return
        e = self.env
        if self.battery < e.battery_land and self.mode is not Mode.LAND:
            self._set_mode(Mode.LAND, "battery_critical")
            self._battery_state(BatteryState.LAND)
            return
        if self.mode is Mode.HOLD_LEVEL or not x.position_valid:
            return                       # cannot navigate home without position: GNSS rules apply
        if self.battery < e.battery_reserve + self._return_cost(x) + 0.10:
            self._battery_state(BatteryState.LOW)   # warning: 10 points before the return trigger
        if self.mode is not Mode.RETURN and self.battery < e.battery_reserve + self._return_cost(x):
            self._set_mode(Mode.RETURN, "battery_return_reserve")
            self._battery_state(BatteryState.RETURN)
        elif self.mode is not Mode.RETURN and math.hypot(x.p[0], x.p[1]) > e.geofence_radius + 5.0:
            self._set_mode(Mode.RETURN, "geofence_breach")
        elif self.mode is Mode.FLY and not ok:
            if self.mission and not self.mission_done:
                self._set_mode(Mode.MISSION, "rc_link_lost_resume_mission")
            else:
                self._set_mode(Mode.RETURN, "rc_link_lost")

    def drain_rate(self) -> float | None:
        """Charge fraction used per second over the last 20 s; None until 5 s of history."""
        if len(self.battery_hist) < 2 or self.battery_hist[-1][0] - self.battery_hist[0][0] < 5.0:
            return None
        (t0, b0), (t1, b1) = self.battery_hist[0], self.battery_hist[-1]
        return max(0.0, (b0 - b1) / (t1 - t0))

    def time_to_return(self) -> float | None:
        """Telemetry: seconds until the battery return trigger at the present drain rate
        (0 once reached). None when unknown (no drain history or no drain)."""
        rate = self.drain_rate()
        if not rate:
            return None
        margin = self.battery - self.env.battery_reserve - self._return_cost(self.est.x)
        return max(0.0, margin / rate)

    def _return_cost(self, x) -> float:
        """Battery fraction needed to fly home and land, from the measured drain rate."""
        rate = self.drain_rate()
        if rate is None:
            return 0.0
        e = self.env
        climb = max(0.0, e.return_alt + x.p[2]) / e.max_climb
        t_home = climb + math.hypot(x.p[0], x.p[1]) / e.cruise_speed + max(e.return_alt, -x.p[2]) / e.land_speed
        return 1.3 * rate * t_home

    def _toward(self, x, target: vm.Vec, speed: float) -> vm.Vec:
        v = self.ctrl.velocity_from_position(x, target)
        h = math.hypot(v[0], v[1])
        if h > speed:
            v = (v[0] * speed / h, v[1] * speed / h, v[2])
        return v

    def _mission_setpoint(self, x):
        w = self.mission[self.wp_index]
        if vm.norm(vm.sub(w.p, x.p)) < self.env.wp_radius:
            if self.wp_arrived_at is None:
                self.wp_arrived_at = self.t
            if self.t - self.wp_arrived_at >= w.hold:
                self.wp_arrived_at = None
                if self.wp_index + 1 < len(self.mission):
                    self.wp_index += 1
                    self._event(f"waypoint {self.wp_index} next")
                else:
                    self.mission_done = True
                    if self.link_ok():
                        self.hold_p, self.hold_yaw = w.p, w.yaw
                        self._set_mode(Mode.FLY, "mission_complete_holding_for_pilot")
                    else:
                        self._set_mode(Mode.RETURN, "mission_complete_no_link")
        self.hold_yaw = w.yaw
        tgt = self._terrain_limits(x, w.p, self.env.cruise_speed)
        if self.terrain is not None and -x.p[2] < self.floor_at(x.p[0], x.p[1]) - 1.0:
            return self._toward(x, (x.p[0], x.p[1], tgt[2]), 0.0), w.yaw      # climb straight up first
        return self._toward(x, tgt, self.env.cruise_speed), w.yaw

    def _return_setpoint(self, x):
        e = self.env
        alt = max(e.return_alt, -x.p[2])
        speed = e.cruise_speed
        if self.terrain is not None:
            t = self.terrain
            here, home = (x.p[0], x.p[1]), (0.0, 0.0)
            fl = max(t.along(here, home, lambda n, ee, r: self.floor_at(n, ee)))
            ce = min(t.along(here, home, lambda n, ee, r: self.ceiling_at(n, ee, speed)))
            alt = min(fl, ce)
            if fl > ce:
                speed = 2.0
                if not self.return_slow:
                    self.return_slow = True
                    self._event("return clearance reduced by the ceiling: slow return")
        if math.hypot(x.p[0], x.p[1]) > e.wp_radius:
            if -x.p[2] < alt - 1.0 and math.hypot(x.p[0], x.p[1]) > 5.0:
                return self._toward(x, (x.p[0], x.p[1], -alt), 0.0)        # climb first
            return self._toward(x, (0.0, 0.0, -alt), speed)
        self._set_mode(Mode.LAND, "home_reached")
        self.hold_p = (0.0, 0.0, x.p[2])
        return self._toward(x, (0.0, 0.0, x.p[2]), 0.0)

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
        self.last_saturated = sat
        return ManagerStatus(self.mode, self.reason, self.last_decision, self.last_decision_reason,
                             out, self.est.x, sat, events=self.events,
                             obstacle_sensors_fitted=self.ctrl.c.obstacle_sensors_fitted)
