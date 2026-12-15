import unittest

from fscp.latency_model import ArbitrationPolicy
from fscp.memory_model import (
    MultiResourcePipelineSimulator,
    PipelineResource,
    PipelineSourceProfile,
)
from fscp.rate_schedule import SourceRateProfile


class MultiResourcePipelineSimulatorTests(unittest.TestCase):
    def profile(self, source, route, period=100, phase=0):
        return PipelineSourceProfile(
            SourceRateProfile(source, period_ns=period, phase_ns=phase),
            tuple(route),
        )

    def test_pipeline_latency_is_sum_of_service_and_queue_wait(self):
        simulator = MultiResourcePipelineSimulator(
            (self.profile("sensor", ("compute", "local", "fabric")),),
            (
                PipelineResource("compute", 2, 5),
                PipelineResource("local", 2, 7),
                PipelineResource("fabric", 2, 3),
            ),
        )
        result = simulator.run(start_ns=0, end_ns=1)
        self.assertEqual(result.total_completed, 1)
        self.assertEqual(
            [(x.resource_id, x.service_start_ns, x.service_end_ns)
             for x in result.stage_timings],
            [("compute", 0, 5), ("local", 5, 12), ("fabric", 12, 15)],
        )
        self.assertEqual(result.source_metrics[0].max_end_to_end_ns, 15)

    def test_shared_memory_bank_serializes_independent_compute_clusters(self):
        profiles = (
            self.profile("cluster-a", ("compute-a", "shared-bank"), phase=0),
            self.profile("cluster-b", ("compute-b", "shared-bank"), phase=0),
        )
        resources = (
            PipelineResource("compute-a", 2, 4),
            PipelineResource("compute-b", 2, 4),
            PipelineResource("shared-bank", 4, 10),
        )
        result = MultiResourcePipelineSimulator(
            profiles, resources
        ).run(start_ns=0, end_ns=1)
        bank = next(x for x in result.resource_metrics
                    if x.resource_id == "shared-bank")
        self.assertEqual(bank.completed_stages, 2)
        self.assertEqual(bank.busy_time_ns, 20)
        self.assertEqual(result.makespan_ns, 24)
        self.assertGreater(result.source_metrics[1].max_end_to_end_ns, 14)

    def test_separate_memory_banks_remove_only_bank_contention(self):
        profiles = (
            self.profile("a", ("compute-a", "bank-a")),
            self.profile("b", ("compute-b", "bank-b")),
        )
        resources = (
            PipelineResource("compute-a", 2, 4),
            PipelineResource("compute-b", 2, 4),
            PipelineResource("bank-a", 2, 10),
            PipelineResource("bank-b", 2, 10),
        )
        result = MultiResourcePipelineSimulator(
            profiles, resources
        ).run(start_ns=0, end_ns=1)
        self.assertEqual(result.makespan_ns, 14)
        self.assertEqual(result.total_dropped, 0)

    def test_transfer_link_is_an_explicit_contended_stage(self):
        profiles = (
            self.profile("a", ("local-a", "link")),
            self.profile("b", ("local-b", "link")),
        )
        resources = (
            PipelineResource("local-a", 2, 2),
            PipelineResource("local-b", 2, 2),
            PipelineResource("link", 2, 8),
        )
        result = MultiResourcePipelineSimulator(
            profiles, resources
        ).run(start_ns=0, end_ns=1)
        self.assertEqual(result.makespan_ns, 18)
        self.assertEqual(
            next(x for x in result.resource_metrics
                 if x.resource_id == "link").busy_time_ns,
            16,
        )

    def test_destination_queue_overflow_is_reported_at_downstream_resource(self):
        profiles = (
            self.profile("a", ("source-a", "shared"), period=5),
            self.profile("b", ("source-b", "shared"), period=5),
        )
        resources = (
            PipelineResource("source-a", 2, 10),
            PipelineResource("source-b", 2, 10),
            PipelineResource("shared", 1, 20),
        )
        result = MultiResourcePipelineSimulator(
            profiles, resources
        ).run(start_ns=0, end_ns=11)
        self.assertGreater(result.total_dropped, 0)
        self.assertTrue(all(item.resource_id == "shared" for item in result.drops))

    def test_best_effort_saturation_does_not_contend_when_on_separate_lane(self):
        profiles = (
            self.profile("critical", ("critical-engine",), period=5),
            self.profile("background", ("background-engine",), period=1),
        )
        resources = (
            PipelineResource("critical-engine", 8, 4),
            PipelineResource("background-engine", 1, 10),
        )
        result = MultiResourcePipelineSimulator(
            profiles, resources
        ).run(start_ns=0, end_ns=21)
        critical = next(x for x in result.source_metrics
                        if x.source_id == "critical")
        self.assertEqual(critical.dropped, 0)
        self.assertEqual(critical.max_end_to_end_ns, 4)

    def test_fixed_priority_and_round_robin_are_deterministic(self):
        profiles = (
            self.profile("high", ("shared",), period=5),
            self.profile("low", ("shared",), period=5),
        )
        resources = (PipelineResource("shared", 10, 8),)
        rr = MultiResourcePipelineSimulator(
            profiles, resources, policy=ArbitrationPolicy.ROUND_ROBIN
        )
        fp = MultiResourcePipelineSimulator(
            profiles, resources, policy=ArbitrationPolicy.FIXED_PRIORITY
        )
        rr_result = rr.run(start_ns=0, end_ns=21)
        self.assertEqual(rr_result, rr.run(start_ns=0, end_ns=21))
        self.assertNotEqual(
            rr_result.stage_timings,
            fp.run(start_ns=0, end_ns=21).stage_timings,
        )

    def test_invalid_routes_and_duplicate_resources_are_rejected(self):
        with self.assertRaises(ValueError):
            MultiResourcePipelineSimulator(
                (self.profile("a", ("missing",)),),
                (PipelineResource("known", 1, 1),),
            )
        with self.assertRaises(ValueError):
            MultiResourcePipelineSimulator(
                (self.profile("a", ("x",)),),
                (PipelineResource("x", 1, 1), PipelineResource("x", 2, 2)),
            )

    def test_deadline_misses_and_resource_utilization_are_reported(self):
        simulator = MultiResourcePipelineSimulator(
            (self.profile("a", ("compute", "memory")),),
            (
                PipelineResource("compute", 2, 6),
                PipelineResource("memory", 2, 7),
            ),
            deadline_ns=10,
        )
        result = simulator.run(start_ns=0, end_ns=1)
        self.assertEqual(result.total_deadline_misses, 1)
        self.assertEqual(
            [item.utilization_ppm for item in result.resource_metrics],
            [461538, 538461],
        )


if __name__ == "__main__":
    unittest.main()
