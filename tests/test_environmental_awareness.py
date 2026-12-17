import unittest

from fscp.environmental_awareness import (
    AssessmentStatus,
    ObjectKind,
    ObjectObservation,
    SeparationPolicy,
    assess_scene,
    assess_separation,
)


class EnvironmentalAwarenessTests(unittest.TestCase):
    def setUp(self):
        self.policy = SeparationPolicy(
            max_age_ns=1_000_000_000,
            prediction_horizon_s=10.0,
            protected_radius_m=10.0,
            minimum_confidence=0.5,
        )

    def observation(self, **overrides):
        values = {
            "track_id": "track-a",
            "source_id": "radar-sim-a",
            "kind": ObjectKind.UNKNOWN,
            "timestamp_ns": 1_000_000_000,
            "relative_x_m": 100.0,
            "relative_y_m": 0.0,
            "relative_vx_mps": -10.0,
            "relative_vy_mps": 0.0,
            "confidence": 0.9,
            "uncertainty_radius_m": 0.0,
        }
        values.update(overrides)
        return ObjectObservation(**values)

    def test_predicts_converging_track_as_hazard(self):
        result = assess_separation(
            self.observation(), now_ns=1_000_000_000, policy=self.policy
        )
        self.assertEqual(result.status, AssessmentStatus.HAZARD)
        self.assertAlmostEqual(result.time_to_closest_approach_s, 10.0)
        self.assertAlmostEqual(result.closest_approach_distance_m, 0.0)

    def test_diverging_track_is_clear(self):
        result = assess_separation(
            self.observation(relative_vx_mps=10.0),
            now_ns=1_000_000_000,
            policy=self.policy,
        )
        self.assertEqual(result.status, AssessmentStatus.CLEAR)
        self.assertEqual(result.time_to_closest_approach_s, 0.0)

    def test_near_miss_is_caution(self):
        result = assess_separation(
            self.observation(relative_y_m=15.0),
            now_ns=1_000_000_000,
            policy=self.policy,
        )
        self.assertEqual(result.status, AssessmentStatus.CAUTION)

    def test_uncertainty_expands_effective_protection_margin(self):
        result = assess_separation(
            self.observation(relative_y_m=18.0, uncertainty_radius_m=9.0),
            now_ns=1_000_000_000,
            policy=self.policy,
        )
        self.assertEqual(result.status, AssessmentStatus.HAZARD)
        self.assertEqual(result.uncertainty_adjusted_distance_m, 9.0)

    def test_stale_observation_is_unavailable_not_clear(self):
        result = assess_separation(
            self.observation(timestamp_ns=0),
            now_ns=1_000_000_001,
            policy=self.policy,
        )
        self.assertEqual(result.status, AssessmentStatus.UNAVAILABLE)
        self.assertEqual(result.reason, "observation_stale")

    def test_low_confidence_is_unavailable_not_clear(self):
        result = assess_separation(
            self.observation(confidence=0.1),
            now_ns=1_000_000_000,
            policy=self.policy,
        )
        self.assertEqual(result.status, AssessmentStatus.UNAVAILABLE)

    def test_invalid_numeric_measurement_is_unavailable(self):
        result = assess_separation(
            self.observation(relative_x_m=float("nan")),
            now_ns=1_000_000_000,
            policy=self.policy,
        )
        self.assertEqual(result.status, AssessmentStatus.UNAVAILABLE)
        self.assertEqual(result.reason, "invalid_observation")

    def test_extreme_finite_inputs_that_overflow_projection_are_unavailable(self):
        result = assess_separation(
            self.observation(
                relative_x_m=1e308,
                relative_y_m=1e308,
                relative_vx_mps=-1e308,
                relative_vy_mps=-1e308,
            ),
            now_ns=1_000_000_000,
            policy=self.policy,
        )
        self.assertEqual(result.status, AssessmentStatus.UNAVAILABLE)
        self.assertEqual(result.reason, "non_finite_projection")

    def test_unknown_object_is_still_assessed_conservatively(self):
        result = assess_separation(
            self.observation(kind=ObjectKind.UNKNOWN),
            now_ns=1_000_000_000,
            policy=self.policy,
        )
        self.assertEqual(result.status, AssessmentStatus.HAZARD)

    def test_scene_order_is_deterministic(self):
        items = (
            self.observation(track_id="z-track"),
            self.observation(track_id="a-track", relative_vx_mps=10.0),
        )
        first = assess_scene(items, now_ns=1_000_000_000, policy=self.policy)
        second = assess_scene(tuple(reversed(items)), now_ns=1_000_000_000, policy=self.policy)
        self.assertEqual(first, second)
        self.assertEqual([item.track_id for item in first], ["a-track", "z-track"])

    def test_invalid_policy_is_rejected(self):
        with self.assertRaises(ValueError):
            SeparationPolicy(100, 10.0, 0.0)


if __name__ == "__main__":
    unittest.main()
