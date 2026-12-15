"""Deterministic source-rate schedule model; no hardware clocks or sensor I/O."""
from dataclasses import dataclass


@dataclass(frozen=True)
class SourceRateProfile:
    source_id: str
    period_ns: int
    phase_ns: int = 0

    def __post_init__(self):
        if not self.source_id:
            raise ValueError("source_id must not be empty")
        if self.period_ns <= 0:
            raise ValueError("period_ns must be positive")
        if self.phase_ns < 0:
            raise ValueError("phase_ns must be non-negative")


@dataclass(frozen=True, order=True)
class ScheduledSampleEvent:
    timestamp_ns: int
    source_id: str
    sequence: int


class DeterministicRateSchedule:
    """Generate reproducible idealized periodic source events."""

    def __init__(self, profiles: tuple[SourceRateProfile, ...]):
        if not profiles:
            raise ValueError("at least one rate profile is required")
        ids = [profile.source_id for profile in profiles]
        if len(ids) != len(set(ids)):
            raise ValueError("source identifiers must be unique")
        self._profiles = tuple(profiles)
        self._next_sequence = {profile.source_id: 0 for profile in profiles}

    def events_between(
        self,
        start_ns: int,
        end_ns: int,
    ) -> tuple[ScheduledSampleEvent, ...]:
        """Return events in [start_ns, end_ns), advancing schedule state."""
        if start_ns < 0 or end_ns < start_ns:
            raise ValueError("invalid schedule interval")

        events = []
        for profile in self._profiles:
            sequence = self._next_sequence[profile.source_id]
            timestamp = profile.phase_ns + sequence * profile.period_ns

            if timestamp < start_ns:
                skipped = (start_ns - timestamp + profile.period_ns - 1) // profile.period_ns
                sequence += skipped
                timestamp += skipped * profile.period_ns

            while timestamp < end_ns:
                events.append(ScheduledSampleEvent(
                    timestamp, profile.source_id, sequence
                ))
                sequence += 1
                timestamp += profile.period_ns

            self._next_sequence[profile.source_id] = sequence

        return tuple(sorted(events))

    def next_sequence_numbers(self) -> dict[str, int]:
        return dict(self._next_sequence)
