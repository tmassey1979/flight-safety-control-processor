"""Closed-loop checks of the PL flight-controller reference model (ADR 0010).

Requirements: FSCP-F-011 (layouts, up to 8 motors), F-012 (PL flight control),
F-013 (governed requests, per-fault-class response), F-014 (obstacle avoidance),
S-008 (motors off when disarmed/unrecoverable), S-011 (stable flight, documented limits).
Simulation of an illustrative vehicle only; not flight evidence (FSCP-S-006).
"""
import math
import unittest

from fscp.flight import vecmath as vm
from fscp.flight.manager import Decision, Envelope, FlightManager, Mode, SetpointRequest, Waiver, Waypoint
from fscp.flight.mixer import Layout, LayoutError, Mixer
from fscp.flight.sim import new_flight, run
import dataclasses

from fscp.flight.terrain import TerrainMap
from fscp.flight.vehicle import FIRST_BUILD_8, FIRST_BUILD_COAX, FIRST_BUILD_HEX, SUBSCALE_PRESETS, Cylinder, VehicleParams

DT = 0.002


def fly(duration, script, seed=1, params=None, failed_motors=frozenset(), setup=None,
        rc=lambda t: True, battery=lambda t: 1.0, **kw):
    m, v, s = new_flight(params, seed=seed, failed_motors=failed_motors, **kw)
    if setup:
        setup(m, v, s)

    def on_step(t, m, v, s):
        if rc(t) and every(t, 0.02):          # CRSF frames at 50 Hz while the link is up
            m.rc_frame(t)
        if every(t, 0.1) and battery(t) is not None:     # None: the script feeds pack readings
            m.battery_update(battery(t))
        if abs(t - 0.2) < DT / 2:
            m.arm()
        script(t, m, v, s)

    return m, v, s, run(m, v, s, duration, DT, on_step)


def every(t, period=0.1):
    return round(t / DT) % round(period / DT) == 0


def goto(target, yaw=0.0, start=0.2):
    def script(t, m, v, s):
        if t >= start and every(t):
            m.request(SetpointRequest("position", target, yaw, t))
    return script


def tilt_deg(q):
    r, p, _ = vm.q_to_euler(q)
    return math.degrees(max(abs(r), abs(p)))


class MixerTests(unittest.TestCase):
    def test_all_layouts_hover_without_saturation(self):
        for layout, n in ((Layout.QUAD_X, 4), (Layout.HEX_X, 6), (Layout.OCTO_X, 8), (Layout.COAX_X8, 8)):
            mx = Mixer(layout, 0.3, 0.016, 10.0, n)
            r = mx.mix(19.6, 0.0, 0.0, 0.0)
            self.assertFalse(r.saturated, layout)
            self.assertAlmostEqual(r.collective, 19.6, places=6)
            self.assertEqual(len(r.thrusts), n)

    def test_mixer_produces_requested_wrench(self):
        mx = Mixer(Layout.HEX_X, 0.3, 0.016, 10.0, 6)
        r = mx.mix(20.0, 0.4, -0.3, 0.05)
        roll = sum(-mo.y * t for mo, t in zip(mx.motors, r.thrusts))
        pitch = sum(mo.x * t for mo, t in zip(mx.motors, r.thrusts))
        yaw = sum(mo.spin * 0.016 * t for mo, t in zip(mx.motors, r.thrusts))
        self.assertAlmostEqual(roll, 0.4, places=6)
        self.assertAlmostEqual(pitch, -0.3, places=6)
        self.assertAlmostEqual(yaw, 0.05, places=6)

    def test_saturation_keeps_roll_pitch_before_yaw_and_thrust(self):
        mx = Mixer(Layout.QUAD_X, 0.3, 0.016, 10.0, 4)
        r = mx.mix(38.0, 1.5, 0.0, 0.3)
        self.assertTrue(r.saturated)
        roll = sum(-mo.y * t for mo, t in zip(mx.motors, r.thrusts))
        self.assertAlmostEqual(roll, 1.5, places=6)
        self.assertTrue(all(0.0 <= t <= 10.0 for t in r.thrusts))

    def test_invalid_layouts_fail_closed(self):
        with self.assertRaises(LayoutError):
            Mixer(Layout.OCTO_X, 0.3, 0.016, 10.0, 6)          # count mismatch
        with self.assertRaises(LayoutError):
            Mixer("octo", 0.3, 0.016, 10.0, 8)                  # unknown layout
        with self.assertRaises(LayoutError):
            Mixer(Layout.QUAD_X, 0.3, 0.016, 10.0, 4, frozenset({1}))  # quad cannot lose a motor

    def test_octo_and_hex_reconfigure_after_a_motor_loss(self):
        for layout, n in ((Layout.OCTO_X, 8), (Layout.HEX_X, 6), (Layout.COAX_X8, 8)):
            mx = Mixer(layout, 0.3, 0.016, 10.0, n, frozenset({0}))
            r = mx.mix(19.6, 0.0, 0.0, 0.0)
            self.assertEqual(r.thrusts[0], 0.0)
            self.assertAlmostEqual(r.collective, 19.6, places=6)


class ClosedLoopTests(unittest.TestCase):
    def test_takeoff_and_hover_holds_position_all_layouts(self):
        for layout, n in ((Layout.QUAD_X, 4), (Layout.HEX_X, 6), (Layout.OCTO_X, 8), (Layout.COAX_X8, 8)):
            params = VehicleParams(layout=layout, motor_count=n, t_max=80.0 / n)
            m, v, s, r = fly(10.0, goto((0.0, 0.0, -5.0)), params=params)
            end = [x for x in r.samples if x.t > 7.0]
            self.assertEqual(r.status.mode, Mode.FLY, layout)
            for x in end:
                self.assertLess(abs(x.p[2] + 5.0), 0.3, layout)
                self.assertLess(math.hypot(x.p[0], x.p[1]), 0.3, layout)
                self.assertLess(tilt_deg(x.q), 3.0, layout)

    def test_waypoint_move_respects_tilt_limit_and_arrives(self):
        m, v, s, r = fly(16.0, goto((15.0, 5.0, -5.0)))
        self.assertTrue(all(tilt_deg(x.q) < 35.0 for x in r.samples))  # 30 deg command limit + attitude-loop overshoot
        last = r.samples[-1]
        self.assertLess(math.hypot(last.p[0] - 15.0, last.p[1] - 5.0), 0.5)

    def test_wind_gust_is_rejected(self):
        def script(t, m, v, s):
            goto((0.0, 0.0, -5.0))(t, m, v, s)
            v.wind = (4.0, 0.0, 0.0) if 6.0 <= t < 9.0 else (0.0, 0.0, 0.0)
        m, v, s, r = fly(14.0, script)
        self.assertTrue(all(math.hypot(x.p[0], x.p[1]) < 1.5 for x in r.samples))
        self.assertLess(math.hypot(r.samples[-1].p[0], r.samples[-1].p[1]), 0.3)

    def test_obstacle_in_path_is_not_hit(self):
        def setup(m, v, s):
            s.obstacles = [Cylinder(12.0, 0.0, 0.5)]
        m, v, s, r = fly(16.0, goto((25.0, 0.0, -4.0)), setup=setup)
        closest = min(x.min_obstacle for x in r.samples)
        self.assertGreater(closest, 1.0, "vehicle got inside 1 m of the obstacle")
        self.assertTrue(any(x.obstacle_limited for x in r.samples))

    def test_radar_loss_caps_speed(self):
        def script(t, m, v, s):
            if t > 3.0:
                s.failed.add("radar")
            goto((30.0, 0.0, -4.0))(t, m, v, s)
        m, v, s, r = fly(12.0, script)
        late = [x for x in r.samples if x.t > 5.0]
        self.assertTrue(all(math.hypot(x.v[0], x.v[1]) < 1.3 for x in late))

    def test_gnss_loss_holds_level_then_recovers(self):
        def script(t, m, v, s):
            goto((0.0, 0.0, -5.0))(t, m, v, s)
            if 6.0 <= t < 12.0:
                s.failed.add("gnss")
            else:
                s.failed.discard("gnss")
        m, v, s, r = fly(16.0, script)
        modes = {x.mode for x in r.samples if 7.0 < x.t < 12.0}
        self.assertEqual(modes, {"hold_level"})
        self.assertTrue(all(abs(x.p[2] + 5.0) < 0.6 and tilt_deg(x.q) < 5.0 for x in r.samples if 7.0 < x.t < 12.0))
        self.assertEqual(r.status.mode, Mode.FLY)

    def test_primary_altitude_loss_lands_on_gnss_height(self):
        def script(t, m, v, s):
            goto((0.0, 0.0, -4.0))(t, m, v, s)
            if t > 6.0:
                s.failed.update({"baro", "range"})
        m, v, s, r = fly(20.0, script)
        self.assertEqual(r.status.mode, Mode.DISARMED)
        self.assertTrue(v.s.on_ground)
        self.assertTrue(any("primary_altitude_invalid" in e for e in m.events))

    def test_all_altitude_sources_lost_lands_blind_then_disarms(self):
        def script(t, m, v, s):
            goto((0.0, 0.0, -4.0))(t, m, v, s)
            if t > 6.0:
                s.failed.update({"baro", "range", "gnss"})
        m, v, s, r = fly(25.0, script)
        self.assertEqual(r.status.mode, Mode.DISARMED)
        self.assertTrue(v.s.on_ground)
        self.assertTrue(all(tilt_deg(x.q) < 10.0 for x in r.samples if x.t > 6.0))

    def test_single_imu_loss_keeps_flying(self):
        def script(t, m, v, s):
            goto((0.0, 0.0, -5.0))(t, m, v, s)
            if t > 5.0:
                s.failed.add("imu0")
        m, v, s, r = fly(10.0, script)
        self.assertEqual(r.status.mode, Mode.FLY)
        self.assertLess(abs(r.samples[-1].p[2] + 5.0), 0.3)

    def test_all_imus_lost_is_documented_unrecoverable(self):
        def script(t, m, v, s):
            goto((0.0, 0.0, -5.0))(t, m, v, s)
            if t > 5.0:
                s.failed.update({"imu0", "imu1"})
        m, v, s, r = fly(6.0, script)
        self.assertEqual(r.status.mode, Mode.MOTORS_OFF)
        self.assertEqual(r.status.reason, "no_inertial_data")

    def test_octo_motor_failure_reconfigures_and_lands(self):
        def script(t, m, v, s):
            goto((0.0, 0.0, -5.0))(t, m, v, s)
            if abs(t - 6.0) < DT / 2:
                v.failed = frozenset({2})
                m.report_motor_failure(2)
        m, v, s, r = fly(22.0, script)
        self.assertTrue(all(tilt_deg(x.q) < 15.0 for x in r.samples))
        self.assertEqual(r.status.mode, Mode.DISARMED)
        self.assertTrue(v.s.on_ground)

    def _motor_out(self, layout, n, fm):
        def script(t, m, v, s):
            goto((0.0, 0.0, -5.0))(t, m, v, s)
            if abs(t - 6.0) < DT / 2:
                v.failed = frozenset({fm})
                m.report_motor_failure(fm)
        params = SUBSCALE_PRESETS[n] if layout in (Layout.QUAD_X, Layout.HEX_X, Layout.OCTO_X) else \
            dataclasses.replace(SUBSCALE_PRESETS[8], layout=layout)
        m, v, s, r = fly(22.0, script, params=params)
        after = [x for x in r.samples if x.t > 6.0]
        touch = next((x for x in after if x.p[2] > -0.05), None)
        return m, v, r, max(tilt_deg(x.q) for x in r.samples), touch

    def test_octo_and_coax_survive_any_single_motor_loss(self):
        # Owner, 2026-12-22: support 4, 6 or 8 motors. 8-motor layouts: small transient, normal landing.
        for layout in (Layout.OCTO_X, Layout.COAX_X8):
            for fm in range(8):
                m, v, r, tilt, touch = self._motor_out(layout, 8, fm)
                self.assertEqual(r.status.mode, Mode.DISARMED, (layout, fm))
                self.assertLess(tilt, 5.0, (layout, fm))
                self.assertLess(touch.v[2], 1.0, (layout, fm))

    def test_subscale_presets_hover_across_motor_time_constants(self):
        for n, preset in SUBSCALE_PRESETS.items():
            for tau in (0.03, 0.05, 0.10):
                m, v, s, r = fly(10.0, goto((0.0, 0.0, -5.0)), params=dataclasses.replace(preset, motor_tau=tau))
                end = [x for x in r.samples if x.t > 7.0]
                self.assertEqual(r.status.mode, Mode.FLY, (n, tau))
                self.assertLess(max(abs(x.p[2] + 5.0) for x in end), 0.3, (n, tau))
                self.assertLess(max(tilt_deg(x.q) for x in end), 3.0, (n, tau))

    def test_hex_survives_any_single_motor_loss_with_a_hard_transient(self):
        # Hex-X: lands after any single loss, but yaw authority is marginal. Measured on the
        # 6-motor preset: transient tilt up to about 29 deg, drift up to about 16 m, touchdown
        # up to about 2.3 m/s.
        for fm in range(6):
            m, v, r, tilt, touch = self._motor_out(Layout.HEX_X, 6, fm)
            self.assertEqual(r.status.mode, Mode.DISARMED, fm)
            self.assertTrue(v.s.on_ground, fm)
            self.assertLess(tilt, 35.0, fm)
            self.assertLess(touch.v[2], 3.0, fm)

    def test_quad_motor_loss_is_documented_unrecoverable(self):
        # S-011 coverage limit: a quad cannot keep attitude control after losing a motor.
        # The manager reports it and commands LAND with best-effort mixing, but the vehicle tumbles.
        m, v, r, tilt, touch = self._motor_out(Layout.QUAD_X, 4, 0)
        self.assertTrue(any("cannot reconfigure" in e for e in m.events))
        self.assertTrue(any("land (motor_0_failed)" in e for e in m.events))
        self.assertGreater(tilt, 90.0)

    def test_invalid_layout_register_cannot_arm(self):
        m, v, s, r = fly(2.0, goto((0.0, 0.0, -5.0)), layout_register=(Layout.HEX_X, 8))
        self.assertEqual(r.status.mode, Mode.DISARMED)
        self.assertTrue(v.s.on_ground)
        self.assertEqual(sum(v.s.thrusts), 0.0)


class RequestGovernanceTests(unittest.TestCase):
    def _decisions(self, requests):
        m, v, s = new_flight()

        def script(t, m, v, s):
            m.rc_frame(t)
            for when, req in requests:
                if abs(t - when) < DT / 2:
                    m.request(req(t))
        run(m, v, s, 1.0, DT, script)
        return [(d, r) for _, d, r in m.decisions]

    def test_accept_constrain_reject(self):
        d = self._decisions([
            (0.3, lambda t: SetpointRequest("position", (1.0, 0.0, -5.0), 0.0, t)),
            (0.4, lambda t: SetpointRequest("position", (500.0, 0.0, -200.0), 0.0, t)),
            (0.5, lambda t: SetpointRequest("velocity", (20.0, 0.0, -9.0), 0.0, t)),
            (0.6, lambda t: SetpointRequest("velocity", (float("nan"), 0.0, 0.0), 0.0, t)),
            (0.7, lambda t: SetpointRequest("position", (0.0, 0.0, -5.0), 0.0, t - 2.0)),
            (0.8, lambda t: SetpointRequest("teleport", (0.0, 0.0, -5.0), 0.0, t)),
        ])
        self.assertEqual(d[0], (Decision.ACCEPT, "within_envelope"))
        self.assertEqual(d[1], (Decision.CONSTRAIN, "geofence+altitude_ceiling"))
        self.assertEqual(d[2], (Decision.CONSTRAIN, "speed+climb_rate"))
        self.assertEqual(d[3], (Decision.REJECT, "malformed"))
        self.assertEqual(d[4], (Decision.REJECT, "stale"))
        self.assertEqual(d[5], (Decision.REJECT, "malformed"))

    def test_request_stream_loss_holds_position(self):
        def script(t, m, v, s):
            if t < 6.0:
                goto((5.0, 0.0, -5.0))(t, m, v, s)
        m, v, s, r = fly(14.0, script)
        self.assertTrue(any("request stale" in e for e in m.events))
        self.assertEqual(r.status.mode, Mode.FLY)
        self.assertLess(abs(r.samples[-1].p[2] + 5.0), 0.5)


if __name__ == "__main__":
    unittest.main()


class FixedPointMixerTests(unittest.TestCase):
    """The bit-exact RTL twin must agree with the float reference (FSCP-F-011, F-012)."""

    def test_fixed_matches_float_within_quantization(self):
        import random
        from fscp.flight.fixed_mixer import F_FRAC, LAYOUT_CODES, build_tables, mix_fixed, select
        rng = random.Random(3)
        tables = build_tables(0.30, 0.016)
        one = 1 << F_FRAC
        for _ in range(500):
            code = rng.choice(list(LAYOUT_CODES))
            layout, n = LAYOUT_CODES[code]
            fail = rng.choice([None] * 3 + list(range(n)))
            mask = 0 if fail is None else 1 << fail
            tbl, valid, reconfig = select(tables, code, n, mask)
            if not reconfig:
                continue
            thrust, l, m_, y = rng.uniform(0, 60), rng.uniform(-2, 2), rng.uniform(-2, 2), rng.uniform(-0.3, 0.3)
            out, _ = mix_fixed(tbl, valid, int(thrust * one), int(l * one), int(m_ * one), int(y * one), 10 * one)
            ref = Mixer(layout, 0.30, 0.016, 10.0, n, frozenset() if fail is None else {fail}).mix(thrust, l, m_, y)
            for got, exp in zip(out, ref.thrusts):
                self.assertAlmostEqual(got / one, exp, delta=1e-3)

    def test_fixed_invalid_configurations_are_all_zero(self):
        from fscp.flight.fixed_mixer import build_tables, mix_fixed, select
        tables = build_tables(0.30, 0.016)
        for code, count, mask in ((0, 4, 0), (3, 6, 0), (3, 8, 0b11), (1, 4, 0b10000)):
            tbl, valid, _ = select(tables, code, count, mask)
            self.assertFalse(valid)
            self.assertEqual(mix_fixed(tbl, valid, 20 << 16, 0, 0, 0, 10 << 16)[0], [0] * 8)


class MissionAndLinkLossTests(unittest.TestCase):
    """Owner, 2026-12-22: on RC link loss keep flying the planned mission, take the link back if
    it returns, otherwise finish the mission and return home. Only a received kill cuts motors.
    FSCP-F-015, S-013."""
    WPS = (Waypoint((0.0, 0.0, -10.0)), Waypoint((30.0, 0.0, -10.0), hold=1.0),
           Waypoint((30.0, 30.0, -12.0)), Waypoint((0.0, 30.0, -10.0)))

    def _mission(self, duration, rc=lambda t: True, battery=lambda t: 1.0, extra=None, wps=None):
        def setup(m, v, s):
            self.assertEqual(m.load_mission(wps or self.WPS), (True, "ok"))

        def script(t, m, v, s):
            if abs(t - 0.4) < DT / 2:
                self.assertTrue(m.start_mission())
            if extra:
                extra(t, m, v, s)
        return fly(duration, script, setup=setup, rc=rc, battery=battery,
                   params=SUBSCALE_PRESETS[8])

    def _visited(self, r, p, tol=1.5):
        return any(vm.norm(vm.sub(x.p, p)) < tol for x in r.samples)

    def test_mission_with_link_completes_and_holds_for_pilot(self):
        m, v, s, r = self._mission(70.0)
        for w in self.WPS:
            self.assertTrue(self._visited(r, w.p), w)
        self.assertEqual(r.status.mode, Mode.FLY)
        self.assertEqual(r.status.reason, "mission_complete_holding_for_pilot")

    def test_link_lost_for_good_finishes_mission_then_returns_home_and_lands(self):
        m, v, s, r = self._mission(110.0, rc=lambda t: t < 8.0)
        for w in self.WPS:
            self.assertTrue(self._visited(r, w.p), w)
        self.assertTrue(any("mission_complete_no_link" in e for e in m.events))
        self.assertEqual(r.status.mode, Mode.DISARMED)
        self.assertLess(math.hypot(v.s.p[0], v.s.p[1]), 1.5)
        self.assertTrue(v.s.on_ground)

    def test_link_returns_mid_mission_and_mission_continues(self):
        m, v, s, r = self._mission(70.0, rc=lambda t: not (8.0 < t < 20.0))
        self.assertTrue(any("rc link lost (both links)" in e for e in m.events))
        self.assertTrue(any("rc link restored" in e for e in m.events))
        self.assertEqual(r.status.reason, "mission_complete_holding_for_pilot")

    def test_pilot_requests_rejected_while_link_lost(self):
        def extra(t, m, v, s):
            if 10.0 < t < 12.0 and every(t):
                m.request(SetpointRequest("position", (0.0, 0.0, -5.0), 0.0, t))
        m, v, s, r = self._mission(14.0, rc=lambda t: t < 8.0, extra=extra)
        self.assertTrue(any(d[2] == "rc_link_lost" for d in m.decisions))
        self.assertEqual(r.status.mode, Mode.MISSION)

    def test_pilot_takeover_while_link_up(self):
        def extra(t, m, v, s):
            if t > 10.0 and every(t):
                m.request(SetpointRequest("position", (5.0, 0.0, -5.0), 0.0, t))
        m, v, s, r = self._mission(20.0, extra=extra)
        self.assertTrue(any("pilot_takeover" in e for e in m.events))
        self.assertEqual(r.status.mode, Mode.FLY)

    def test_manual_flight_link_loss_with_no_mission_returns_home(self):
        m, v, s, r = fly(60.0, lambda t, m, v, s: goto((20.0, 10.0, -8.0))(t, m, v, s) if t < 8.0 else None,
                         rc=lambda t: t < 8.0, params=SUBSCALE_PRESETS[8])
        self.assertTrue(any("(rc_link_lost)" in e for e in m.events))
        self.assertEqual(r.status.mode, Mode.DISARMED)
        self.assertLess(math.hypot(v.s.p[0], v.s.p[1]), 1.5)

    def test_low_battery_overrides_mission_even_without_link(self):
        m, v, s, r = self._mission(80.0, rc=lambda t: t < 5.0, battery=lambda t: 1.0 - t / 60.0)
        self.assertTrue(any("battery_return_reserve" in e for e in m.events))
        self.assertFalse(any("mission_complete" in e for e in m.events))
        self.assertTrue(v.s.on_ground)
        self.assertLess(math.hypot(v.s.p[0], v.s.p[1]), 1.5)

    def test_critical_battery_lands_in_place(self):
        m, v, s, r = self._mission(40.0, battery=lambda t: 0.05 if t > 12.0 else 1.0)
        self.assertTrue(any("battery_critical" in e for e in m.events))
        self.assertEqual(r.status.mode, Mode.DISARMED)

    def test_no_link_before_takeoff_cannot_arm(self):
        m, v, s, r = fly(3.0, goto((0.0, 0.0, -5.0)), rc=lambda t: False)
        self.assertEqual(r.status.mode, Mode.DISARMED)
        self.assertTrue(any("no RC link" in e for e in m.events))
        self.assertTrue(v.s.on_ground)

    def test_rc_kill_stops_motors(self):
        def extra(t, m, v, s):
            if abs(t - 10.0) < DT / 2:
                m.rc_frame(t, kill=True)
        m, v, s, r = self._mission(12.0, extra=extra)
        self.assertEqual(r.status.mode, Mode.MOTORS_OFF)
        self.assertEqual(r.status.reason, "rc_kill")

    def test_bad_missions_are_rejected_whole_and_locked_in_flight(self):
        m, v, s = new_flight(SUBSCALE_PRESETS[8])
        self.assertEqual(m.load_mission([Waypoint((500.0, 0.0, -10.0))])[1], "wp0_outside_geofence")
        self.assertEqual(m.load_mission([Waypoint((5.0, 0.0, -150.0))])[1], "wp0_altitude")
        self.assertEqual(m.load_mission([Waypoint((5.0, 0.0, float("nan")))])[1], "wp0_malformed")
        self.assertEqual(m.load_mission([])[1], "bad_length")
        self.assertEqual(m.load_mission([Waypoint((1.0, 0.0, -5.0))] * 65)[1], "bad_length")
        m.mode = Mode.MISSION
        self.assertEqual(m.load_mission(self.WPS)[1], "locked_while_armed")


class BackupLinkTests(unittest.TestCase):
    """Owner, 2026-12-22: backup pilot control over 915 MHz (rc2_rx). Primary has priority while
    healthy; backup takes over if the primary is lost or on its take-over switch. Mission
    link-loss behaviour needs both links lost (F-015)."""
    WPS = MissionAndLinkLossTests.WPS

    def _fly(self, duration, primary, backup, takeover=lambda t: False):
        def setup(m, v, s):
            m.load_mission(self.WPS)

        def script(t, m, v, s):
            if every(t, 0.02) and backup(t):
                m.rc_frame(t, link=2, takeover=takeover(t))
            if abs(t - 0.4) < DT / 2:
                m.start_mission()
        return fly(duration, script, setup=setup, rc=primary, params=SUBSCALE_PRESETS[8])

    def test_primary_lost_backup_up_is_not_link_loss(self):
        m, v, s, r = self._fly(15.0, primary=lambda t: t < 5.0, backup=lambda t: True)
        self.assertTrue(any("pilot link 1 -> 2" in e for e in m.events))
        self.assertFalse(any("rc link lost" in e for e in m.events))
        self.assertEqual(m.active_link, 2)

    def test_backup_takeover_switch_while_primary_healthy(self):
        m, v, s, r = self._fly(10.0, primary=lambda t: True, backup=lambda t: True, takeover=lambda t: t > 5.0)
        self.assertTrue(any("backup take-over" in e for e in m.events))
        self.assertEqual(m.active_link, 2)

    def test_primary_regains_priority_when_takeover_released(self):
        m, v, s, r = self._fly(10.0, primary=lambda t: True, backup=lambda t: True,
                               takeover=lambda t: 3.0 < t < 6.0)
        self.assertEqual(m.active_link, 1)

    def test_both_links_lost_starts_mission_link_loss(self):
        m, v, s, r = self._fly(12.0, primary=lambda t: t < 5.0, backup=lambda t: t < 7.0)
        self.assertTrue(any("rc link lost (both links)" in e for e in m.events))
        self.assertEqual(r.status.mode, Mode.MISSION)

    def test_backup_kill_stops_motors(self):
        def setup(m, v, s):
            m.load_mission(self.WPS)

        def script(t, m, v, s):
            if abs(t - 0.4) < DT / 2:
                m.start_mission()
            if abs(t - 6.0) < DT / 2:
                m.rc_frame(t, kill=True, link=2)
        m, v, s, r = fly(8.0, script, setup=setup, params=SUBSCALE_PRESETS[8])
        self.assertEqual(r.status.reason, "rc_kill")


class FlyHereTests(unittest.TestCase):
    """Ground-station "fly here" (goto): latched target, governor-checked, stick overrides."""
    def test_goto_is_latched_and_reached(self):
        def script(t, m, v, s):
            if abs(t - 1.0) < DT / 2:
                m.request(SetpointRequest("goto", (20.0, 10.0, -8.0), 0.0, t))
        m, v, s, r = fly(20.0, script, params=SUBSCALE_PRESETS[8])
        self.assertLess(vm.norm(vm.sub(v.s.p, (20.0, 10.0, -8.0))), 0.5)
        self.assertEqual(r.status.mode, Mode.FLY)

    def test_goto_outside_geofence_is_constrained(self):
        d = RequestGovernanceTests()._decisions([(0.3, lambda t: SetpointRequest("goto", (500.0, 0.0, -10.0), 0.0, t))])
        self.assertEqual(d[0], (Decision.CONSTRAIN, "geofence"))

    def test_stick_request_replaces_goto(self):
        def script(t, m, v, s):
            if abs(t - 1.0) < DT / 2:
                m.request(SetpointRequest("goto", (20.0, 0.0, -8.0), 0.0, t))
            if t > 4.0 and every(t):
                m.request(SetpointRequest("velocity", (0.0, 0.0, 0.0), 0.0, t))
        m, v, s, r = fly(10.0, script, params=SUBSCALE_PRESETS[8])
        self.assertLess(v.s.p[0], 15.0)


class AltitudeCeilingAndWaiverTests(unittest.TestCase):
    """Owner, 2026-12-22: max 400 ft, higher only with a waiver entered in the app."""
    NOW = 1_798_000_000
    W = Waiver("107W-2026-01234", 150.0, NOW - 86400, NOW + 86400, "Terry", "test field")

    def _mgr(self):
        m, v, s = new_flight(SUBSCALE_PRESETS[8])
        m.set_utc(self.NOW)
        return m

    def test_default_ceiling_is_400_ft(self):
        m = self._mgr()
        self.assertAlmostEqual(m.ceiling(), 121.92)
        self.assertEqual(m.load_mission([Waypoint((5.0, 0.0, -130.0))])[1], "wp0_altitude")

    def test_valid_waiver_raises_ceiling_for_mission(self):
        m = self._mgr()
        self.assertEqual(m.load_waiver(self.W), (True, "ok"))
        self.assertEqual(m.ceiling(), 150.0)
        self.assertEqual(m.load_mission([Waypoint((5.0, 0.0, -140.0))]), (True, "ok"))
        self.assertEqual(m.load_mission([Waypoint((5.0, 0.0, -160.0))])[1], "wp0_altitude")

    def test_expired_or_future_or_malformed_waiver_is_refused(self):
        m = self._mgr()
        self.assertEqual(m.load_waiver(dataclasses.replace(self.W, valid_to=self.NOW - 10))[1], "not_valid_now")
        self.assertEqual(m.load_waiver(dataclasses.replace(self.W, valid_from=self.NOW + 10))[1], "not_valid_now")
        self.assertEqual(m.load_waiver(dataclasses.replace(self.W, number=" "))[1], "malformed")
        self.assertEqual(m.load_waiver(dataclasses.replace(self.W, ceiling_m=float("nan")))[1], "malformed")
        m2, _, _ = new_flight(SUBSCALE_PRESETS[8])
        self.assertEqual(m2.load_waiver(self.W)[1], "no_utc_time")

    def test_waiver_locked_while_armed(self):
        m = self._mgr()
        m.mode = Mode.FLY
        self.assertEqual(m.load_waiver(self.W)[1], "locked_while_armed")

    def test_requests_capped_at_400_ft_without_waiver(self):
        def script(t, m, v, s):
            if abs(t - 0.3) < DT / 2:
                m.request(SetpointRequest("position", (0.0, 0.0, -140.0), 0.0, t))
        m, v, s, r = fly(0.5, script, params=SUBSCALE_PRESETS[8])
        self.assertEqual(m.decisions[0][1:], (Decision.CONSTRAIN, "altitude_ceiling"))
        self.assertAlmostEqual(m.active.target[2], -121.92)

    def test_mission_above_ceiling_cannot_arm_after_waiver_expires(self):
        m = self._mgr()
        m.load_waiver(self.W)
        m.load_mission([Waypoint((5.0, 0.0, -140.0))])
        m.set_utc(self.NOW + 2 * 86400)          # waiver has expired by takeoff time
        m.last_rc_t[1] = m.t
        m.est.x.attitude_valid = True
        self.assertFalse(m.arm())
        self.assertTrue(any("waiver missing or expired" in e for e in m.events))

    def test_waiver_expiring_during_planned_flight_does_not_raise_ceiling(self):
        m = self._mgr()
        m.load_waiver(dataclasses.replace(self.W, valid_to=self.NOW + 600))   # 10 min left, flight 30 min
        m.last_rc_t[1] = m.t
        m.est.x.attitude_valid = True
        self.assertTrue(m.arm())
        self.assertAlmostEqual(m._flight_ceiling, 121.92)


def sloped_map(slope_e=0.2, rows=40, cols=40, cell=10.0, bump=None, **kw):
    """Synthetic FSTR table centred on home (0, 0): ground rises slope_e m per m eastward."""
    lo, hi = [], []
    for r in range(rows):
        for c in range(cols):
            e0, e1 = (c - cols / 2) * cell, (c - cols / 2 + 1) * cell
            g0, g1 = slope_e * e0, slope_e * e1
            if bump and bump(r, c):
                g1 += 40.0
            lo.append(math.floor(min(g0, g1) * 10))
            hi.append(math.ceil(max(g0, g1) * 10))
    mlat, mlon = 111_000.0, 85_000.0
    return TerrainMap.build(lo, hi, rows, cols, cell, 40.0 - rows / 2 * cell / mlat,
                            -90.0 - cols / 2 * cell / mlon, m_per_deg_lat=mlat, m_per_deg_lon=mlon, **kw)


class TerrainTests(unittest.TestCase):
    """Owner, 2026-12-22: USGS ground data so the 400 ft limit and the trip home follow the
    ground, with a 30 m tree clearance (setting). FSCP-S-013."""
    HOME = (40.0, -90.0)

    def _mgr(self, blob=None):
        m, v, s = new_flight(SUBSCALE_PRESETS[8])
        m.env = dataclasses.replace(m.env, geofence_radius=90.0)   # 90 + 50 + 10 m fits the 400 m test map
        ok, why = m.load_terrain(blob or sloped_map(), *self.HOME)
        self.assertTrue(ok, why)
        return m

    def test_format_roundtrip_and_corruption_refused(self):
        blob = sloped_map()
        t = TerrainMap.parse(blob)
        self.assertEqual((t.rows, t.cols, t.cell_m, t.clearance_m, t.margin_m), (40, 40, 10.0, 30.0, 5.0))
        m, v, s = new_flight(SUBSCALE_PRESETS[8])
        bad = bytearray(blob); bad[100] ^= 1
        self.assertEqual(m.load_terrain(bytes(bad), *self.HOME), (False, "payload_crc"))
        bad = bytearray(blob); bad[9] ^= 1
        self.assertEqual(m.load_terrain(bytes(bad), *self.HOME), (False, "header_crc"))
        self.assertEqual(m.load_terrain(blob[:-4], *self.HOME), (False, "bad_length"))
        self.assertEqual(m.terrain_status, "refused:bad_length")

    def test_table_not_covering_geofence_is_refused(self):
        m, v, s = new_flight(SUBSCALE_PRESETS[8])
        self.assertEqual(m.load_terrain(sloped_map(rows=16, cols=16), *self.HOME)[1], "does_not_cover_geofence")
        # default geofence 100 m needs 160 m of cover; a 300 m square (150 m) is refused
        self.assertEqual(m.load_terrain(sloped_map(rows=30, cols=30), *self.HOME)[1], "does_not_cover_geofence")

    def test_lookup_off_the_table_fails_safe(self):
        t = TerrainMap.parse(sloped_map()).bind_home(*self.HOME)
        self.assertEqual(t.lowest_within(0.0, 195.0, 50.0), -math.inf)
        self.assertEqual(t.highest_within(0.0, 195.0, 10.0), math.inf)

    def test_ceiling_follows_ground(self):
        m = self._mgr()
        # uphill (east) the ceiling rises; downhill (west) it falls, looking ahead 50 m at 5 m/s
        self.assertGreater(m.ceiling_at(0.0, 80.0, 5.0), m.ceiling_at(0.0, 0.0, 5.0))
        self.assertLess(m.ceiling_at(0.0, -80.0, 5.0), 121.92 - 5.0)
        # at home: lowest ground within 50 m (west) is -10 m; home cell highest is +2 m; margin 5 m
        self.assertAlmostEqual(m.ceiling_at(0.0, 0.0, 5.0), 121.92 - 10.0 - 2.0 - 5.0, places=6)

    def test_floor_is_highest_ground_plus_30_m_from_home_lowest(self):
        m = self._mgr()
        # highest ground within one cell is +4 m (next cell east); home cell lowest is 0; +30 m
        self.assertAlmostEqual(m.floor_at(0.0, 0.0), 4.0 - 0.0 + 30.0, places=6)

    def test_mission_below_tree_floor_or_above_ceiling_is_refused(self):
        m = self._mgr()
        self.assertEqual(m.load_mission([Waypoint((0.0, 60.0, -20.0))])[1], "wp0_below_terrain_floor")
        self.assertEqual(m.load_mission([Waypoint((0.0, -60.0, -110.0))])[1], "wp0_above_terrain_ceiling")
        self.assertEqual(m.load_mission([Waypoint((0.0, 0.0, -50.0)), Waypoint((0.0, 60.0, -60.0))]), (True, "ok"))

    def test_leg_between_waypoints_is_checked_not_just_waypoints(self):
        bump = lambda r, c: r == 20 and c == 25          # a 40 m spike between the two waypoints
        m = self._mgr(sloped_map(slope_e=0.0, bump=bump))
        why = m.load_mission([Waypoint((5.0, 0.0, -40.0)), Waypoint((5.0, 85.0, -40.0))])[1]
        self.assertEqual(why, "wp1_below_terrain_floor")

    def test_goto_below_floor_is_raised(self):
        m = self._mgr()
        m.last_rc_t[1] = 0.0
        m.request(SetpointRequest("goto", (0.0, 60.0, -10.0), 0.0, 0.0))
        m._take_requests()
        self.assertEqual(m.last_decision, Decision.CONSTRAIN)
        self.assertIn("terrain_floor", m.last_decision_reason)
        self.assertLessEqual(m.active.target[2], -m.floor_at(0.0, 60.0) + 1e-9)

    def test_mission_climbs_straight_up_to_floor_before_moving(self):
        def setup(m, v, s):
            self.assertTrue(m.load_terrain(sloped_map(slope_e=0.0), *self.HOME)[0])
            self.assertEqual(m.load_mission([Waypoint((0.0, 0.0, -35.0)), Waypoint((40.0, 0.0, -35.0))]), (True, "ok"))

        def script(t, m, v, s):
            if abs(t - 0.4) < DT / 2:
                m.start_mission()
        m, v, s, r = fly(30.0, script, setup=setup, params=SUBSCALE_PRESETS[8])
        floor = m.floor_at(0.0, 0.0)
        for x in r.samples:
            if -x.p[2] < floor - 2.0:
                self.assertLess(math.hypot(x.p[0], x.p[1]), 1.5)
        self.assertTrue(any(vm.norm(vm.sub(x.p, (40.0, 0.0, -35.0))) < 1.5 for x in r.samples))

    def test_return_home_flies_above_highest_ground_on_the_way(self):
        def setup(m, v, s):
            self.assertTrue(m.load_terrain(sloped_map(slope_e=0.1), *self.HOME)[0])
            self.assertEqual(m.load_mission([Waypoint((0.0, 0.0, -40.0)), Waypoint((0.0, 80.0, -50.0))]), (True, "ok"))

        def script(t, m, v, s):
            if abs(t - 0.4) < DT / 2:
                m.start_mission()
        m, v, s, r = fly(160.0, script, setup=setup, rc=lambda t: t < 3.0, params=SUBSCALE_PRESETS[8])
        self.assertTrue(any("mission_complete_no_link" in e for e in m.events))
        ret = [x for x in r.samples if x.mode == "return"]
        self.assertTrue(ret)
        for x in ret:
            if math.hypot(x.p[0], x.p[1]) > 10.0:
                self.assertGreater(-x.p[2], m.floor_at(x.p[0], x.p[1]) - 3.0)
        self.assertEqual(r.status.mode, Mode.DISARMED)

    def test_no_table_keeps_above_takeoff_rule(self):
        m, v, s = new_flight(SUBSCALE_PRESETS[8])
        self.assertEqual(m.terrain_status, "absent")
        self.assertEqual(m.ceiling_at(0.0, 500.0, 5.0), 121.92)
        self.assertEqual(m.floor_at(0.0, 500.0), 0.0)


class FirstBuildTests(unittest.TestCase):
    """Owner's cost cuts, 2026-12-22: Tarot 5008 motors, no radar pods on the first flights."""
    def test_first_build_survives_any_single_motor_loss(self):
        for fm in range(8):
            def script(t, m, v, s, fm=fm):
                goto((0.0, 0.0, -5.0))(t, m, v, s)
                if abs(t - 6.0) < DT / 2:
                    v.failed = frozenset({fm})
                    m.report_motor_failure(fm)
            m, v, s, r = fly(22.0, script, params=FIRST_BUILD_8)
            self.assertEqual(r.status.mode, Mode.DISARMED, fm)
            self.assertLess(max(tilt_deg(x.q) for x in r.samples), 5.0, fm)

    def test_no_obstacle_sensors_is_a_visible_configuration_not_a_speed_cap(self):
        from fscp.flight.control import ControlParams
        cp = ControlParams(obstacle_sensors_fitted=False)
        m, v, s, r = fly(12.0, goto((30.0, 0.0, -5.0)), params=FIRST_BUILD_8, control=cp)
        self.assertTrue(any("NO OBSTACLE SENSORS FITTED" in e for e in m.events))
        self.assertFalse(r.status.obstacle_sensors_fitted)
        self.assertGreater(max(math.hypot(x.v[0], x.v[1]) for x in r.samples), 2.0)

    def test_fitted_but_silent_obstacle_sensors_still_cap_speed(self):
        m, v, s, r = fly(12.0, goto((30.0, 0.0, -5.0)), params=FIRST_BUILD_8,
                         setup=lambda m, v, s: s.failed.add("radar"))
        self.assertTrue(r.status.obstacle_sensors_fitted)
        self.assertLess(max(math.hypot(x.v[0], x.v[1]) for x in r.samples), 1.3)


class CoaxFirstBuildTests(unittest.TestCase):
    """Owner, 2026-12-22: 8 motors stacked top and bottom on 4 arms (COAX_X8), with lower
    rotors 20 % weaker than commanded (unknown to the controller)."""
    def _fail(self, motors):
        def script(t, m, v, s):
            goto((0.0, 0.0, -5.0))(t, m, v, s)
            if abs(t - 6.0) < DT / 2:
                v.failed = frozenset(motors)
                for i in motors:
                    m.report_motor_failure(i)
        return fly(22.0, script, params=FIRST_BUILD_COAX)

    def test_hover_with_weaker_lower_rotors(self):
        m, v, s, r = fly(12.0, goto((0.0, 0.0, -5.0)), params=FIRST_BUILD_COAX)
        end = [x for x in r.samples if x.t > 9.0]
        self.assertLess(max(abs(x.p[2] + 5.0) for x in end), 0.3)
        self.assertLess(max(tilt_deg(x.q) for x in end), 3.0)

    def test_any_single_motor_loss_lands_normally(self):
        for fm in range(8):
            m, v, s, r = self._fail({fm})
            self.assertEqual(r.status.mode, Mode.DISARMED, fm)
            self.assertLess(max(tilt_deg(x.q) for x in r.samples), 5.0, fm)

    def test_losing_a_whole_arm_is_marginal(self):
        # S-011 coverage limit. Three arms of counter-rotating pairs keep authority on all axes but
        # run saturated. At 8.5 kg with 70 % lower rotors (configured right) the simulation does
        # not flip, but transient tilt reaches about 50 deg and touchdown about 5.6 m/s: a hard
        # landing, not a safe one. If the real lower rotors are stronger than configured, it flips.
        for arm in range(4):
            m, v, s, r = self._fail({arm, arm + 4})
            self.assertEqual(r.status.mode, Mode.DISARMED, arm)
            self.assertLess(max(tilt_deg(x.q) for x in r.samples), 75.0, arm)

    def test_losing_all_top_or_all_bottom_motors_lands_normally(self):
        # Sizing thread's wiring: top four on one 4-in-1 ESC and battery, bottom four on the other.
        # Losing either group leaves a counter-rotating quad on all four arms (lower rotors leave
        # the wake when the top ones stop). Peak command about 72 %.
        for group in ({0, 1, 2, 3}, {4, 5, 6, 7}):
            m, v, s, r = self._fail(group)
            self.assertEqual(r.status.mode, Mode.DISARMED, group)
            self.assertLess(max(tilt_deg(x.q) for x in r.samples), 5.0, group)

    def test_mixer_efficiency_table_gives_requested_real_wrench(self):
        eff = (1.0, 1.0, 1.0, 1.0, 0.7, 0.7, 0.7, 0.7)
        mx = Mixer(Layout.COAX_X8, 0.4, 0.018, 29.4, 8, eff=eff)
        r = mx.mix(80.0, 0.5, -0.3, 0.1)
        real = [t * e for t, e in zip(r.thrusts, eff)]
        self.assertAlmostEqual(sum(real), 80.0, places=6)
        self.assertAlmostEqual(sum(-m.y * t for m, t in zip(mx.motors, real)), 0.5, places=6)
        self.assertAlmostEqual(sum(m.spin * 0.018 * t for m, t in zip(mx.motors, real)), 0.1, places=6)
        with self.assertRaises(LayoutError):
            Mixer(Layout.COAX_X8, 0.4, 0.018, 29.4, 8, eff=(1.0,) * 7)


class SinglePackTests(unittest.TestCase):
    """Schematic/sizing threads: with one 10 Ah pack left (120 A continuous), cap total battery
    current at 110 A and LAND."""
    def _fly(self, extra=frozenset()):
        p = FIRST_BUILD_COAX
        peak = [0.0]

        def script(t, m, v, s):
            goto((10.0, 0.0, -8.0))(t, m, v, s)
            if abs(t - 6.0) < DT / 2:
                m.report_battery_packs(1)
                if extra:
                    v.failed = frozenset(extra)
                    for i in extra:
                        m.report_motor_failure(i)
            if t > 6.2:
                amps = sum(p.motor_current_full_a * (max(c, 0.0) / p.t_max) ** 1.5
                           for i, c in enumerate(v.s.thrusts) if i not in v.failed)
                peak[0] = max(peak[0], amps)
        m, v, s, r = fly(25.0, script, params=p)
        return m, v, r, peak[0]

    def test_one_pack_lands_under_the_current_limit(self):
        m, v, r, amps = self._fly()
        self.assertTrue(any("battery_pack_lost" in e for e in m.events))
        self.assertEqual(r.status.mode, Mode.DISARMED)
        self.assertLess(amps, 110.0)
        self.assertLess(max(tilt_deg(x.q) for x in r.samples if x.t > 6.0), 5.0)

    def test_one_pack_and_one_motor_still_lands_under_the_limit(self):
        m, v, r, amps = self._fly({0})
        self.assertEqual(r.status.mode, Mode.DISARMED)
        self.assertLess(amps, 110.0)

    def test_cap_math(self):
        m, v, s = new_flight(FIRST_BUILD_COAX)
        m.report_battery_packs(1)
        # 8 motors x 25 A x f^1.5 = 110 A  ->  f = 0.671
        self.assertAlmostEqual(m.t_cap / FIRST_BUILD_COAX.t_max, (110.0 / 200.0) ** (2 / 3), places=6)


class SeparatePackTests(unittest.TestCase):
    """Power board 2026-12-22: pack 1 (INA228 0x40) feeds M0-M3, pack 2 (0x44) feeds M4-M7."""
    def _lose(self, pack):
        p = FIRST_BUILD_COAX

        def script(t, m, v, s):
            goto((0.0, 0.0, -5.0))(t, m, v, s)
            if abs(t - 6.0) < DT / 2:
                v.failed = frozenset(p.pack_motors[pack])
                m.report_pack_lost(pack)
        return fly(22.0, script, params=p)

    def test_losing_either_pack_turns_its_motors_off_and_lands(self):
        for pack in (1, 2):
            m, v, s, r = self._lose(pack)
            self.assertTrue(any(f"battery pack {pack} lost" in e for e in m.events))
            self.assertEqual(m.disabled, frozenset(FIRST_BUILD_COAX.pack_motors[pack]))
            self.assertEqual(m.t_cap, FIRST_BUILD_COAX.t_max)    # no shared-bus cap needed
            self.assertEqual(r.status.mode, Mode.DISARMED)
            self.assertLess(max(tilt_deg(x.q) for x in r.samples), 5.0)

    def test_low_battery_uses_the_lowest_pack(self):
        m, v, s = new_flight(FIRST_BUILD_COAX)
        m.battery_update(0.8, pack=1)
        m.battery_update(0.3, pack=2)
        self.assertEqual(m.battery, 0.3)


class HexFirstBuildTests(unittest.TestCase):
    """Owner, 2026-12-22: first build is 6 motors on 6 arms, packs joined on one bus."""
    def _fail(self, motors, pack=False):
        def script(t, m, v, s):
            goto((0.0, 0.0, -5.0))(t, m, v, s)
            if abs(t - 6.0) < DT / 2:
                if pack:
                    m.report_battery_packs(1)
                if motors:
                    v.failed = frozenset(motors)
                    for i in motors:
                        m.report_motor_failure(i)
        return fly(24.0, script, params=FIRST_BUILD_HEX)

    def test_any_single_motor_loss_lands_but_hard(self):
        # Measured: 23-53 deg tilt, 9-16 m drift, touchdown up to about 4 m/s (motor 1), heading held.
        for fm in range(6):
            m, v, s, r = self._fail({fm})
            self.assertEqual(r.status.mode, Mode.DISARMED, fm)
            self.assertLess(max(tilt_deg(x.q) for x in r.samples), 60.0, fm)

    def test_one_pack_lost_on_joined_bus_lands_normally(self):
        m, v, s, r = self._fail(set(), pack=True)
        self.assertEqual(r.status.mode, Mode.DISARMED)
        self.assertLess(max(tilt_deg(x.q) for x in r.samples), 5.0)

    def test_three_motors_on_one_controller_cannot_be_survived(self):
        # S-011 limit: any 3 of 6 lost (alternating = no yaw control; adjacent = thrust centre
        # off the CG). Do not put three motors on one 4-in-1 controller.
        for group in ((0, 2, 4), (1, 3, 5), (0, 1, 2), (3, 4, 5)):
            with self.assertRaises(LayoutError):
                Mixer(Layout.HEX_X, 0.5, 0.018, 29.4, 6, frozenset(group))


class StateFrameTests(unittest.TestCase):
    """State frame on rc_tx (F-015, S-013): per-pack voltage/current/charge and battery state."""

    def test_crc_check_value(self):
        from fscp.flight.telemetry import crc16
        self.assertEqual(crc16(b"123456789"), 0x29B1)

    def test_battery_drain_shows_in_frames_warning_then_return(self):
        from fscp.flight.manager import BatteryState
        from fscp.flight.telemetry import FRAME_LEN, decode_state, encode_state
        frames = []

        def script(t, m, v, s):
            goto((60.0, 0.0, -10.0))(t, m, v, s)
            if every(t, 0.1):
                charge = max(0.0, 0.55 - t / 300.0)        # draining, both packs
                for pack, amps in ((1, 42.0), (2, 40.5)):
                    m.pack_update(pack, 21.0 + 4.2 * charge, amps, charge)
            if every(t, 0.2):                              # 5 Hz
                frames.append(encode_state(m))

        m, v, s, r = fly(95.0, script, params=FIRST_BUILD_HEX, battery=lambda t: None)
        self.assertTrue(all(len(f) == FRAME_LEN for f in frames))
        dec = [decode_state(f) for f in frames]
        self.assertTrue(all(d is not None for d in dec))
        states = [d["battery_state"] for d in dec]
        self.assertIn(BatteryState.LOW, states)
        self.assertIn(BatteryState.RETURN, states)
        self.assertLess(states.index(BatteryState.LOW), states.index(BatteryState.RETURN))
        mid = dec[len(dec) // 3]
        self.assertAlmostEqual(mid["packs"][0]["amps"], 42.0)
        self.assertAlmostEqual(mid["packs"][1]["amps"], 40.5)
        self.assertGreater(mid["packs"][0]["volts"], 21.0)
        self.assertEqual(mid["charge_pct"], min(p["charge_pct"] for p in mid["packs"]))
        self.assertGreater(max(d["north_m"] for d in dec), 5.0)
        ttr = [d["time_to_return_s"] for d in dec]
        self.assertIsNone(ttr[0])                                   # no drain history yet
        first_return = states.index(BatteryState.RETURN)
        self.assertGreater(ttr[first_return - 25], 0)               # counting down before it
        self.assertLessEqual(ttr[first_return], 1)

    def test_corrupt_or_short_frames_are_dropped(self):
        from fscp.flight.telemetry import decode_state, encode_state
        m, v, s = new_flight(FIRST_BUILD_HEX)
        f = bytearray(encode_state(m))
        self.assertIsNotNone(decode_state(bytes(f)))
        d = decode_state(bytes(f))
        self.assertIsNone(d["packs"][0]["volts"])   # no reading yet
        f[30] ^= 0x01
        self.assertIsNone(decode_state(bytes(f)))
        self.assertIsNone(decode_state(bytes(f[:-1])))

    def test_critical_charge_reports_land(self):
        from fscp.flight.manager import BatteryState
        from fscp.flight.telemetry import decode_state, encode_state
        frames = []

        def script(t, m, v, s):
            goto((0.0, 0.0, -5.0))(t, m, v, s)
            if every(t, 0.1):
                m.pack_update(1, 21.4, 30.0, 0.05 if t > 6.0 else 0.9)
            if every(t, 0.2):
                frames.append(decode_state(encode_state(m)))

        fly(9.0, script, params=FIRST_BUILD_HEX, battery=lambda t: None)
        self.assertEqual(frames[-1]["battery_state"], BatteryState.LAND)
        self.assertEqual(frames[-1]["mode"], Mode.LAND)
        self.assertEqual(frames[-1]["packs"][0]["charge_pct"], 5)

    def test_pack_loss_is_reported(self):
        from fscp.flight.manager import BatteryState
        from fscp.flight.telemetry import decode_state, encode_state
        m, v, s = new_flight(FIRST_BUILD_HEX)
        m.report_battery_packs(1)
        d = decode_state(encode_state(m))
        self.assertEqual(d["battery_state"], BatteryState.PACK_LOST)
        self.assertEqual(d["packs_ok"], 1)

    def test_home_frame_and_long_range_rates(self):
        from fscp.flight.telemetry import (HOME_LEN, LONG_RANGE, TelemetryTx, decode_home, decode_state)
        tx, sent = TelemetryTx(LONG_RANGE), []

        def setup(m, v, s):
            m.set_home(38.6270001, -90.1994042, 142.5)

        def script(t, m, v, s):
            goto((0.0, 0.0, -5.0))(t, m, v, s)
            sent.extend((t, f) for f in tx.poll(t, m))

        m, v, s, r = fly(65.0, script, params=FIRST_BUILD_HEX, setup=setup)
        homes = [(t, decode_home(f)) for t, f in sent if len(f) == HOME_LEN]
        states = [(t, decode_state(f)) for t, f in sent if len(f) != HOME_LEN]
        self.assertTrue(all(h["home_set"] for _, h in homes))
        self.assertAlmostEqual(homes[0][1]["lat_deg"], 38.6270001, places=6)
        self.assertAlmostEqual(homes[0][1]["lon_deg"], -90.1994042, places=6)
        self.assertAlmostEqual(homes[0][1]["alt_msl_m"], 142.5)
        self.assertTrue(any(abs(t - 0.2) < 0.01 for t, _ in homes))      # sent at arming
        self.assertEqual(len([1 for t, _ in homes if t > 1.0]), 2)        # then every 30 s
        self.assertTrue(all(d is not None for _, d in states))
        self.assertAlmostEqual(len(states) / 65.0, 1.0, delta=0.05)      # 1 Hz on long range
        bytes_per_s = sum(len(f) for _, f in sent) / 65.0
        self.assertLess(bytes_per_s, 52.0)       # fits the slowest long-range downlink
        m.set_home(0.0, 0.0, 0.0)                                         # ignored in flight
        self.assertEqual(m.home[0], 38.6270001)
