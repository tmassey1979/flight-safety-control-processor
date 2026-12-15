import unittest

from fscp.rate_schedule import (
    DeterministicRateSchedule,
    SourceRateProfile,
)


class DeterministicRateScheduleTests(unittest.TestCase):
    def test_generates_events_at_configured_periods(self):
        schedule = DeterministicRateSchedule((
            SourceRateProfile("fast", period_ns=10),
            SourceRateProfile("slow", period_ns=25, phase_ns=5),
        ))
        events = schedule.events_between(0, 31)
        self.assertEqual(
            [(event.timestamp_ns, event.source_id, event.sequence) for event in events],
            [
                (0, "fast", 0),
                (5, "slow", 0),
                (10, "fast", 1),
                (20, "fast", 2),
                (30, "fast", 3),
                (30, "slow", 1),
            ],
        )

    def test_interval_is_start_inclusive_and_end_exclusive(self):
        schedule = DeterministicRateSchedule((
            SourceRateProfile("sensor", period_ns=10),
        ))
        events = schedule.events_between(10, 30)
        self.assertEqual(
            [event.timestamp_ns for event in events], [10, 20]
        )

    def test_adjacent_intervals_do_not_duplicate_or_lose_events(self):
        schedule = DeterministicRateSchedule((
            SourceRateProfile("sensor", period_ns=10),
        ))
        first = schedule.events_between(0, 20)
        second = schedule.events_between(20, 40)
        self.assertEqual(
            [event.timestamp_ns for event in first + second],
            [0, 10, 20, 30],
        )

    def test_late_start_counts_elapsed_sequence_numbers(self):
        schedule = DeterministicRateSchedule((
            SourceRateProfile("sensor", period_ns=10),
        ))
        events = schedule.events_between(25, 36)
        self.assertEqual(
            [(event.timestamp_ns, event.sequence) for event in events],
            [(30, 3)],
        )

    def test_equal_time_events_have_deterministic_order(self):
        schedule = DeterministicRateSchedule((
            SourceRateProfile("z-source", period_ns=10),
            SourceRateProfile("a-source", period_ns=10),
        ))
        events = schedule.events_between(0, 1)
        self.assertEqual(
            [event.source_id for event in events],
            ["a-source", "z-source"],
        )

    def test_invalid_profiles_are_rejected(self):
        with self.assertRaises(ValueError):
            SourceRateProfile("sensor", period_ns=0)
        with self.assertRaises(ValueError):
            DeterministicRateSchedule(())

    def test_duplicate_sources_are_rejected(self):
        with self.assertRaises(ValueError):
            DeterministicRateSchedule((
                SourceRateProfile("sensor", 10),
                SourceRateProfile("sensor", 20),
            ))


if __name__ == "__main__":
    unittest.main()
