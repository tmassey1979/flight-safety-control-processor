import unittest

from fscp.queued_ingress import BoundedSensorIngress, EnqueueStatus
from fscp.sensor_fabric import (
    FabricValidity,
    SampleStatus,
    SensorFabric,
    SensorPolicy,
    SensorSample,
)


class BoundedSensorIngressTests(unittest.TestCase):
    def setUp(self):
        fabric = SensorFabric(
            (SensorPolicy("imu-a", 1_000), SensorPolicy("nav-a", 2_000)),
            max_skew_ns=500,
        )
        self.ingress = BoundedSensorIngress(
            fabric, capacities={"imu-a": 2, "nav-a": 1}
        )

    def sample(self, source="imu-a", sequence=1, timestamp=100):
        return SensorSample(
            source_id=source,
            sequence=sequence,
            timestamp_ns=timestamp,
            payload_version=1,
            payload_digest=f"digest-{source}-{sequence}",
            integrity_ok=True,
        )

    def test_queues_samples_in_fifo_order(self):
        self.assertEqual(
            self.ingress.enqueue(self.sample(sequence=1)), EnqueueStatus.QUEUED
        )
        self.assertEqual(
            self.ingress.enqueue(self.sample(sequence=2, timestamp=110)),
            EnqueueStatus.QUEUED,
        )
        drained = self.ingress.drain("imu-a", now_ns=120, max_items=2)
        self.assertEqual(drained.sample_results, (SampleStatus.ACCEPTED, SampleStatus.ACCEPTED))
        self.assertEqual(drained.remaining_depth, 0)

    def test_overflow_rejects_new_sample_without_overwriting_queue(self):
        self.ingress.enqueue(self.sample(sequence=1))
        self.ingress.enqueue(self.sample(sequence=2, timestamp=110))
        result = self.ingress.enqueue(self.sample(sequence=3, timestamp=120))
        self.assertEqual(result, EnqueueStatus.OVERFLOW)

        drained = self.ingress.drain("imu-a", now_ns=130, max_items=2)
        self.assertEqual(
            drained.sample_results,
            (SampleStatus.ACCEPTED, SampleStatus.ACCEPTED),
        )

    def test_overflow_is_latched_and_degrades_snapshot(self):
        self.ingress.enqueue(self.sample(sequence=1))
        self.ingress.enqueue(self.sample(sequence=2, timestamp=110))
        self.ingress.enqueue(self.sample(sequence=3, timestamp=120))
        snapshot = self.ingress.snapshot(now_ns=130)

        self.assertEqual(snapshot.validity, FabricValidity.DEGRADED)
        self.assertEqual(snapshot.overflow_sources, ("imu-a",))
        imu_metrics = snapshot.queues[0]
        self.assertEqual(imu_metrics.overflow_count, 1)
        self.assertTrue(imu_metrics.overflow_latched)

    def test_tracks_queue_high_watermark_and_depth(self):
        self.ingress.enqueue(self.sample(sequence=1))
        self.ingress.enqueue(self.sample(sequence=2, timestamp=110))
        metrics = self.ingress.metrics()[0]
        self.assertEqual(metrics.depth, 2)
        self.assertEqual(metrics.high_watermark, 2)
        self.assertEqual(metrics.accepted_count, 2)

    def test_sources_have_independent_queue_capacity(self):
        self.ingress.enqueue(self.sample(sequence=1))
        self.ingress.enqueue(self.sample(source="nav-a", timestamp=105))
        self.assertEqual(
            self.ingress.enqueue(self.sample(source="nav-a", sequence=2, timestamp=106)),
            EnqueueStatus.OVERFLOW,
        )
        self.assertEqual(
            self.ingress.enqueue(self.sample(sequence=2, timestamp=110)),
            EnqueueStatus.QUEUED,
        )

    def test_unknown_source_is_not_queued(self):
        self.assertEqual(
            self.ingress.enqueue(self.sample(source="other")),
            EnqueueStatus.UNKNOWN_SOURCE,
        )

    def test_drain_is_bounded(self):
        # Use a three-item queue here so this test isolates the drain budget
        # rather than exercising the two-item overflow behavior covered above.
        fabric = SensorFabric(
            (SensorPolicy("imu-a", 1_000), SensorPolicy("nav-a", 2_000)),
            max_skew_ns=500,
        )
        ingress = BoundedSensorIngress(
            fabric, capacities={"imu-a": 3, "nav-a": 1}
        )
        for sequence in range(1, 4):
            self.assertEqual(
                ingress.enqueue(
                    self.sample(sequence=sequence, timestamp=100 + sequence)
                ),
                EnqueueStatus.QUEUED,
            )

        drained = ingress.drain("imu-a", now_ns=110, max_items=1)
        self.assertEqual(drained.processed_count, 1)
        self.assertEqual(drained.remaining_depth, 2)

    def test_invalid_drain_budget_is_rejected(self):
        with self.assertRaises(ValueError):
            self.ingress.drain("imu-a", now_ns=110, max_items=0)

    def test_unknown_drain_source_is_rejected(self):
        with self.assertRaises(KeyError):
            self.ingress.drain("other", now_ns=110, max_items=1)


if __name__ == "__main__":
    unittest.main()
