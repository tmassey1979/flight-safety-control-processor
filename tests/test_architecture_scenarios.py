import unittest

from fscp.architecture_scenarios import build_architecture_scenarios
from fscp.latency_model import ArbitrationPolicy


class ArchitectureScenarioTests(unittest.TestCase):
    def test_all_candidates_use_the_same_source_workload(self):
        scenarios = build_architecture_scenarios()
        self.assertEqual(
            [scenario.name for scenario in scenarios],
            ["centralized", "distributed", "hybrid"],
        )
        source_sets = [
            tuple(profile.rate.source_id for profile in scenario.simulator._profiles)
            for scenario in scenarios
        ]
        self.assertTrue(all(item == source_sets[0] for item in source_sets))

    def test_each_candidate_is_repeatable_and_accounts_for_every_arrival(self):
        for scenario in build_architecture_scenarios():
            with self.subTest(topology=scenario.name):
                first = scenario.simulator.run(start_ns=0, end_ns=2_000)
                second = scenario.simulator.run(start_ns=0, end_ns=2_000)
                self.assertEqual(first, second)
                self.assertEqual(
                    first.total_arrivals,
                    first.total_completed + first.total_dropped,
                )
                self.assertGreater(len(first.resource_metrics), 0)
                self.assertTrue(all(
                    metric.utilization_ppm <= 1_000_000
                    for metric in first.resource_metrics
                ))

    def test_hybrid_has_explicit_critical_and_background_resource_isolation(self):
        hybrid = next(
            item for item in build_architecture_scenarios()
            if item.name == "hybrid"
        )
        routes = {
            profile.rate.source_id: profile.route
            for profile in hybrid.simulator._profiles
        }
        self.assertEqual(
            routes["inertial-a"],
            (
                "ingress-critical", "compute-critical", "memory-critical",
                "dma-critical", "fabric-critical",
            ),
        )
        self.assertEqual(
            routes["logging"],
            (
                "ingress-background", "compute-background", "memory-background",
                "dma-background", "fabric-background",
            ),
        )
        self.assertTrue(set(routes["inertial-a"]).isdisjoint(routes["logging"]))

    def test_arbitration_policy_is_applied_to_each_candidate(self):
        scenarios = build_architecture_scenarios(
            policy=ArbitrationPolicy.FIXED_PRIORITY
        )
        self.assertTrue(all(
            item.simulator._policy is ArbitrationPolicy.FIXED_PRIORITY
            for item in scenarios
        ))


if __name__ == "__main__":
    unittest.main()
