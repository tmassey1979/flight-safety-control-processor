import unittest

from fscp.latency_model import ArbitrationPolicy, DeterministicLatencySimulator
from fscp.rate_schedule import SourceRateProfile
from fscp.topology_model import ResourceTopologyLatencySimulator


class ResourceTopologyLatencySimulatorTests(unittest.TestCase):
    def setUp(self):
        self.profiles = (
            SourceRateProfile("control", period_ns=100),
            SourceRateProfile("navigation", period_ns=100),
            SourceRateProfile("diagnostics", period_ns=100),
        )
        self.capacities = {"control": 4, "navigation": 4, "diagnostics": 4}
        self.service = {"control": 10, "navigation": 10, "diagnostics": 10}

    def make_simulator(self, assignment):
        return ResourceTopologyLatencySimulator(
            self.profiles,
            capacities=self.capacities,
            service_time_ns=self.service,
            resource_by_source=assignment,
        )

    def test_shared_topology_matches_single_resource_baseline(self):
        shared = self.make_simulator({
            "control": "shared", "navigation": "shared",
            "diagnostics": "shared",
        }).run(start_ns=0, end_ns=1)
        baseline = DeterministicLatencySimulator(
            self.profiles,
            capacities=self.capacities,
            service_time_ns=self.service,
            policy=ArbitrationPolicy.ROUND_ROBIN,
        ).run(start_ns=0, end_ns=1)
        self.assertEqual(shared.samples, baseline.samples)
        self.assertEqual(shared.dropped_samples, baseline.dropped_samples)
        self.assertEqual(shared.source_metrics, baseline.source_metrics)
        self.assertEqual(shared.makespan_ns, baseline.makespan_ns)
        self.assertEqual(shared.resource_count, 1)

    def test_dedicated_resources_run_concurrently(self):
        dedicated = self.make_simulator({
            "control": "lane-control",
            "navigation": "lane-navigation",
            "diagnostics": "lane-diagnostics",
        }).run(start_ns=0, end_ns=1)
        shared = self.make_simulator({
            "control": "shared", "navigation": "shared",
            "diagnostics": "shared",
        }).run(start_ns=0, end_ns=1)
        self.assertEqual(dedicated.makespan_ns, 10)
        self.assertEqual(shared.makespan_ns, 30)
        self.assertEqual(dedicated.max_queue_wait_ns, 0)
        self.assertEqual(dedicated.resource_count, 3)

    def test_grouped_resources_contend_only_within_their_group(self):
        grouped = self.make_simulator({
            "control": "critical",
            "navigation": "critical",
            "diagnostics": "background",
        }).run(start_ns=0, end_ns=1)
        control = next(x for x in grouped.source_metrics if x.source_id == "control")
        navigation = next(x for x in grouped.source_metrics if x.source_id == "navigation")
        diagnostics = next(x for x in grouped.source_metrics if x.source_id == "diagnostics")
        self.assertGreater(control.max_queue_wait_ns + navigation.max_queue_wait_ns, 0)
        self.assertEqual(diagnostics.max_queue_wait_ns, 0)
        self.assertEqual(grouped.resource_count, 2)
        self.assertEqual(grouped.makespan_ns, 20)

    def test_missing_or_extra_resource_assignment_is_rejected(self):
        with self.assertRaises(ValueError):
            self.make_simulator({"control": "a", "navigation": "b"})
        with self.assertRaises(ValueError):
            self.make_simulator({
                "control": "a", "navigation": "b",
                "diagnostics": "c", "extra": "d",
            })

    def test_blank_resource_identifier_is_rejected(self):
        with self.assertRaises(ValueError):
            self.make_simulator({
                "control": "a", "navigation": " ", "diagnostics": "c",
            })

    def test_same_resource_topology_is_repeatable(self):
        simulator = self.make_simulator({
            "control": "critical", "navigation": "critical",
            "diagnostics": "background",
        })
        self.assertEqual(
            simulator.run(start_ns=0, end_ns=250),
            simulator.run(start_ns=0, end_ns=250),
        )


if __name__ == "__main__":
    unittest.main()
