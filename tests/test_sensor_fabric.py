import unittest

from fscp.sensor_fabric import (
    FabricValidity,
    SampleStatus,
    SensorFabric,
    SensorPolicy,
    SensorSample,
    SourceValidity,
)


class SensorFabricTests(unittest.TestCase):
    def setUp(self):
        self.fabric = SensorFabric(
            (SensorPolicy("imu-a", 100), SensorPolicy("nav-a", 500)),
            max_skew_ns=40,
        )

    def sample(self, source="imu-a", sequence=1, timestamp=1_000, **overrides):
        values = {
            "source_id": source,
            "sequence": sequence,
            "timestamp_ns": timestamp,
            "payload_version": 1,
            "payload_digest": "digest",
            "integrity_ok": True,
        }
        values.update(overrides)
        return SensorSample(**values)

    def test_accepts_first_well_formed_sample(self):
        self.assertEqual(
            self.fabric.ingest(self.sample(), now_ns=1_000),
            SampleStatus.ACCEPTED,
        )

    def test_rejects_unknown_source(self):
        self.assertEqual(
            self.fabric.ingest(self.sample(source="unknown"), now_ns=1_000),
            SampleStatus.UNKNOWN_SOURCE,
        )

    def test_rejects_integrity_failure_without_replacing_latest(self):
        self.fabric.ingest(self.sample(sequence=1), now_ns=1_000)
        result = self.fabric.ingest(
            self.sample(sequence=2, integrity_ok=False), now_ns=1_001
        )
        self.assertEqual(result, SampleStatus.INTEGRITY_FAILURE)
        self.assertEqual(self.fabric.snapshot(now_ns=1_001).observations[0].sequence, 1)

    def test_rejects_future_timestamp(self):
        self.assertEqual(
            self.fabric.ingest(self.sample(timestamp=1_001), now_ns=1_000),
            SampleStatus.FUTURE_TIMESTAMP,
        )

    def test_detects_duplicate_and_out_of_order_sequences(self):
        self.fabric.ingest(self.sample(sequence=4), now_ns=1_000)
        self.assertEqual(
            self.fabric.ingest(self.sample(sequence=4, timestamp=1_001), now_ns=1_001),
            SampleStatus.DUPLICATE_SEQUENCE,
        )
        self.assertEqual(
            self.fabric.ingest(self.sample(sequence=3, timestamp=1_001), now_ns=1_001),
            SampleStatus.OUT_OF_ORDER_SEQUENCE,
        )

    def test_rejects_timestamp_regression(self):
        self.fabric.ingest(self.sample(sequence=1, timestamp=1_000), now_ns=1_000)
        self.assertEqual(
            self.fabric.ingest(self.sample(sequence=2, timestamp=999), now_ns=1_001),
            SampleStatus.TIMESTAMP_REGRESSION,
        )


    def test_sequence_gap_degrades_snapshot_and_reports_missing_count(self):
        self.fabric.ingest(self.sample(sequence=1), now_ns=1_000)
        self.fabric.ingest(self.sample(sequence=4, timestamp=1_010), now_ns=1_010)
        snapshot = self.fabric.snapshot(now_ns=1_010)
        self.assertEqual(snapshot.validity, FabricValidity.DEGRADED)
        self.assertEqual(snapshot.observations[0].reason, "sequence_gap_detected")
        self.assertEqual(snapshot.observations[0].missing_sequence_count, 2)

    def test_contiguous_sample_clears_current_sequence_gap_flag(self):
        self.fabric.ingest(self.sample(sequence=1), now_ns=1_000)
        self.fabric.ingest(self.sample(sequence=3, timestamp=1_010), now_ns=1_010)
        self.fabric.ingest(self.sample(sequence=4, timestamp=1_020), now_ns=1_020)
        self.fabric.ingest(
            self.sample(source="nav-a", sequence=1, timestamp=1_010),
            now_ns=1_020,
        )
        snapshot = self.fabric.snapshot(now_ns=1_020)
        self.assertEqual(snapshot.validity, FabricValidity.VALID)
        self.assertEqual(snapshot.observations[0].reason, "fresh")
        self.assertEqual(snapshot.observations[0].missing_sequence_count, 1)

    def test_snapshot_reports_missing_source(self):
        self.fabric.ingest(self.sample(), now_ns=1_000)
        snapshot = self.fabric.snapshot(now_ns=1_000)
        self.assertEqual(snapshot.validity, FabricValidity.DEGRADED)
        self.assertEqual(snapshot.observations[1].validity, SourceValidity.MISSING)

    def test_snapshot_marks_old_sample_stale(self):
        self.fabric.ingest(self.sample(), now_ns=1_000)
        snapshot = self.fabric.snapshot(now_ns=1_101)
        self.assertEqual(snapshot.observations[0].validity, SourceValidity.STALE)
        self.assertEqual(snapshot.validity, FabricValidity.DEGRADED)

    def test_snapshot_requires_timestamp_coherence(self):
        self.fabric.ingest(self.sample(timestamp=1_000), now_ns=1_000)
        self.fabric.ingest(
            self.sample(source="nav-a", timestamp=950), now_ns=1_000
        )
        snapshot = self.fabric.snapshot(now_ns=1_000)
        self.assertEqual(snapshot.max_timestamp_skew_ns, 50)
        self.assertEqual(snapshot.validity, FabricValidity.DEGRADED)
        self.assertEqual(
            snapshot.observations[0].reason, "snapshot_timestamp_skew"
        )

    def test_coherent_fresh_sources_produce_valid_snapshot(self):
        self.fabric.ingest(self.sample(timestamp=1_000), now_ns=1_000)
        self.fabric.ingest(
            self.sample(source="nav-a", timestamp=980), now_ns=1_000
        )
        snapshot = self.fabric.snapshot(now_ns=1_000)
        self.assertEqual(snapshot.validity, FabricValidity.VALID)
        self.assertEqual(snapshot.max_timestamp_skew_ns, 20)


if __name__ == "__main__":
    unittest.main()
