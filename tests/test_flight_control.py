"""Closed-loop checks of the PL flight-controller reference model (ADR 0010).

Requirements: FSCP-F-011 (layouts, up to 8 motors), F-012 (PL flight control),
F-013 (governed requests, per-fault-class response), F-014 (obstacle avoidance),
S-008 (motors off when disarmed/unrecoverable), S-011 (stable flight, documented limits).
Simulation of an illustrative vehicle only; not flight evidence (FSCP-S-006).
"""
import math
import unittest

from fscp.flight import vecmath as vm
from fscp.flight.manager import Decision, Envelope, FlightManager, Mode, SetpointRequest
from fscp.flight.mixer import Layout, LayoutError, Mixer
from fscp.flight.sim import new_flight, run
import dataclasses

from fscp.flight.vehicle import SUBSCALE_PRESETS, Cylinder, VehicleParams

DT = 0.002


def fly(duration, script, seed=1, params=None, failed_motors=frozenset(), setup=None, **kw):
    m, v, s = new_flight(params, seed=seed, failed_motors=failed_motors, **kw)
    if setup:
        setup(m, v, s)

    def on_step(t, m, v, s):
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
            for when, req in requests:
                if abs(t - when) < DT / 2:
                    m.request(req(t))
        run(m, v, s, 1.0, DT, script)
        return [(d, r) for _, d, r in m.decisions]

    def test_accept_constrain_reject(self):
        d = self._decisions([
            (0.3, lambda t: SetpointRequest("position", (1.0, 0.0, -5.0), 0.0, t)),
            (0.4, lambda t: SetpointRequest("position", (500.0, 0.0, -80.0), 0.0, t)),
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
