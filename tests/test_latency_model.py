import unittest

from fscp.latency_model import (
    ArbitrationPolicy,
    DeterministicLatencySimulator,
)
from fscp.rate_schedule import SourceRateProfile


class DeterministicLatencySimulatorTests(unittest.TestCase):
    def make_simulator(self, policy, *, capacities=None, service=None, deadline=100):
        profiles = (
            SourceRateProfile("fast", period_ns=10),
            SourceRateProfile("slow", period_ns=30),
        )
        return DeterministicLatencySimulator(
            profiles,
            capacities=capacities or {"fast": 8, "slow": 8},
            service_time_ns=service or {"fast": 8, "slow": 8},
            policy=policy,
            deadline_ns=deadline,
        )

    def test_records_wait_service_and_end_to_end_latency(self):
        simulator = DeterministicLatencySimulator(
            (SourceRateProfile("a", 10),),
            capacities={"a": 4},
            service_time_ns={"a": 15},
            deadline_ns=20,
        )
        result = simulator.run(start_ns=0, end_ns=25)
        self.assertEqual(len(result.samples), 3)
        self.assertEqual(
            [(x.arrival_ns, x.service_start_ns, x.service_end_ns,
              x.queue_wait_ns, x.end_to_end_ns, x.deadline_missed)
             for x in result.samples],
            [(0, 0, 15, 0, 15, False),
             (10, 15, 30, 5, 20, False),
             (20, 30, 45, 10, 25, True)],
        )

    def test_queue_capacity_drops_new_arrival_without_evicting_oldest(self):
        simulator = DeterministicLatencySimulator(
            (SourceRateProfile("a", 5),),
            capacities={"a": 1},
            service_time_ns={"a": 20},
        )
        result = simulator.run(start_ns=0, end_ns=16)
        self.assertEqual(
            [(x.sequence, x.arrival_ns) for x in result.dropped_samples],
            [(2, 10), (3, 15)],
        )
        self.assertEqual([x.sequence for x in result.samples], [0, 1])

    def test_round_robin_services_waiting_sources_fairly(self):
        simulator = DeterministicLatencySimulator(
            (SourceRateProfile("a", 5), SourceRateProfile("b", 5)),
            capacities={"a": 8, "b": 8},
            service_time_ns={"a": 10, "b": 10},
            policy=ArbitrationPolicy.ROUND_ROBIN,
        )
        result = simulator.run(start_ns=0, end_ns=16)
        self.assertEqual(
            [x.source_id for x in result.samples[:4]],
            ["a", "b", "a", "b"],
        )

    def test_fixed_priority_can_starve_lower_priority_source(self):
        simulator = DeterministicLatencySimulator(
            (SourceRateProfile("high", 5), SourceRateProfile("low", 10)),
            capacities={"high": 20, "low": 20},
            service_time_ns={"high": 5, "low": 5},
            policy=ArbitrationPolicy.FIXED_PRIORITY,
        )
        result = simulator.run(start_ns=0, end_ns=31)
        low = next(x for x in result.source_metrics if x.source_id == "low")
        self.assertGreater(low.max_queue_wait_ns, 0)
        self.assertGreater(low.max_end_to_end_ns, 5)

    def test_round_robin_reduces_low_priority_wait_vs_fixed_priority(self):
        profiles = (
            SourceRateProfile("high", 5),
            SourceRateProfile("low", 10),
        )
        common = {
            "capacities": {"high": 20, "low": 20},
            "service_time_ns": {"high": 5, "low": 5},
        }
        round_robin = DeterministicLatencySimulator(
            profiles, policy=ArbitrationPolicy.ROUND_ROBIN, **common
        ).run(start_ns=0, end_ns=31)
        fixed_priority = DeterministicLatencySimulator(
            profiles, policy=ArbitrationPolicy.FIXED_PRIORITY, **common
        ).run(start_ns=0, end_ns=31)
        rr_low = next(x for x in round_robin.source_metrics if x.source_id == "low")
        fp_low = next(x for x in fixed_priority.source_metrics if x.source_id == "low")
        self.assertLess(rr_low.max_queue_wait_ns, fp_low.max_queue_wait_ns)

    def test_overloaded_source_records_queueing_and_service_gaps(self):
        simulator = DeterministicLatencySimulator(
            (SourceRateProfile("hot", 2), SourceRateProfile("quiet", 20)),
            capacities={"hot": 2, "quiet": 2},
            service_time_ns={"hot": 5, "quiet": 5},
            policy=ArbitrationPolicy.ROUND_ROBIN,
        )
        result = simulator.run(start_ns=0, end_ns=31)
        hot = next(x for x in result.source_metrics if x.source_id == "hot")
        self.assertGreater(hot.max_queue_wait_ns, 0)
        self.assertGreater(hot.max_service_start_gap_ns, 0)
        self.assertGreater(hot.dropped, 0)

    def test_underloaded_workload_has_no_drops_or_wait(self):
        simulator = DeterministicLatencySimulator(
            (SourceRateProfile("a", 20), SourceRateProfile("b", 30, phase_ns=5)),
            capacities={"a": 2, "b": 2},
            service_time_ns={"a": 2, "b": 2},
        )
        result = simulator.run(start_ns=0, end_ns=100)
        self.assertEqual(result.dropped_samples, ())
        self.assertEqual(result.max_queue_wait_ns, 0)

    def test_same_workload_is_repeatable(self):
        simulator = self.make_simulator(ArbitrationPolicy.ROUND_ROBIN)
        self.assertEqual(
            simulator.run(start_ns=0, end_ns=100),
            simulator.run(start_ns=0, end_ns=100),
        )

    def test_invalid_capacities_and_service_times_are_rejected(self):
        profile = (SourceRateProfile("a", 10),)
        with self.assertRaises(ValueError):
            DeterministicLatencySimulator(
                profile, capacities={"a": 0}, service_time_ns={"a": 1}
            )
        with self.assertRaises(ValueError):
            DeterministicLatencySimulator(
                profile, capacities={"a": 1}, service_time_ns={"a": 0}
            )

    def test_empty_interval_has_no_samples(self):
        simulator = self.make_simulator(ArbitrationPolicy.ROUND_ROBIN)
        result = simulator.run(start_ns=5, end_ns=5)
        self.assertEqual(result.samples, ())
        self.assertEqual(result.dropped_samples, ())


if __name__ == "__main__":
    unittest.main()
