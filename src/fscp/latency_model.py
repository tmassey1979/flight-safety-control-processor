"""Deterministic discrete-event queue/service model; no hardware I/O."""
from collections import deque
from dataclasses import dataclass
from enum import Enum

from .rate_schedule import DeterministicRateSchedule, SourceRateProfile


class ArbitrationPolicy(str, Enum):
    ROUND_ROBIN = "round_robin"
    FIXED_PRIORITY = "fixed_priority"


@dataclass(frozen=True)
class SampleTiming:
    source_id: str
    sequence: int
    arrival_ns: int
    service_start_ns: int
    service_end_ns: int
    queue_wait_ns: int
    service_ns: int
    end_to_end_ns: int
    deadline_missed: bool


@dataclass(frozen=True)
class DroppedSample:
    source_id: str
    sequence: int
    arrival_ns: int
    reason: str = "queue_capacity"


@dataclass(frozen=True)
class SourceLatencyMetrics:
    source_id: str
    arrivals: int
    completed: int
    dropped: int
    deadline_misses: int
    max_queue_depth: int
    max_queue_wait_ns: int
    max_end_to_end_ns: int
    first_service_start_ns: int | None
    last_service_start_ns: int | None
    max_service_start_gap_ns: int


@dataclass(frozen=True)
class LatencySimulationResult:
    policy: ArbitrationPolicy
    samples: tuple[SampleTiming, ...]
    dropped_samples: tuple[DroppedSample, ...]
    source_metrics: tuple[SourceLatencyMetrics, ...]
    max_queue_depth: int
    max_queue_wait_ns: int
    max_end_to_end_ns: int
    makespan_ns: int


class DeterministicLatencySimulator:
    """Single non-preemptive service resource with bounded per-source wait queues.

    Queue capacity counts waiting samples, not the sample currently in service.
    All timestamps and service durations are integer nanoseconds. Events at a
    service-completion timestamp are admitted before the next dispatch decision.
    """

    def __init__(
        self,
        profiles: tuple[SourceRateProfile, ...],
        *,
        capacities: dict[str, int],
        service_time_ns: dict[str, int],
        policy: ArbitrationPolicy = ArbitrationPolicy.ROUND_ROBIN,
        deadline_ns: int | None = None,
    ):
        if not profiles:
            raise ValueError("at least one source profile is required")
        source_ids = tuple(profile.source_id for profile in profiles)
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("source identifiers must be unique")
        if set(capacities) != set(source_ids):
            raise ValueError("capacities must specify every source exactly once")
        if set(service_time_ns) != set(source_ids):
            raise ValueError("service_time_ns must specify every source exactly once")
        if any(type(value) is not int or value <= 0 for value in capacities.values()):
            raise ValueError("queue capacities must be positive integers")
        if any(type(value) is not int or value <= 0 for value in service_time_ns.values()):
            raise ValueError("service times must be positive integers")
        if deadline_ns is not None and (
            type(deadline_ns) is not int or deadline_ns <= 0
        ):
            raise ValueError("deadline_ns must be a positive integer or None")
        try:
            self._policy = ArbitrationPolicy(policy)
        except ValueError as exc:
            raise ValueError("unsupported arbitration policy") from exc

        self._profiles = tuple(profiles)
        self._source_ids = source_ids
        self._capacities = dict(capacities)
        self._service_times = dict(service_time_ns)
        self._deadline_ns = deadline_ns

    def run(self, *, start_ns: int, end_ns: int) -> LatencySimulationResult:
        if type(start_ns) is not int or type(end_ns) is not int:
            raise ValueError("simulation bounds must be integers")
        if start_ns < 0 or end_ns < start_ns:
            raise ValueError("invalid simulation interval")

        schedule = DeterministicRateSchedule(self._profiles)
        arrivals = schedule.events_between(start_ns, end_ns)
        queues = {source_id: deque() for source_id in self._source_ids}
        arrival_counts = {source_id: 0 for source_id in self._source_ids}
        dropped = []
        completed = []
        max_depth = {source_id: 0 for source_id in self._source_ids}
        last_round_robin_source = -1

        event_index = 0
        now = start_ns
        service = None  # (event, service_start_ns, service_end_ns)

        def admit_through(timestamp_ns: int) -> None:
            nonlocal event_index
            while event_index < len(arrivals) and arrivals[event_index].timestamp_ns <= timestamp_ns:
                event = arrivals[event_index]
                event_index += 1
                arrival_counts[event.source_id] += 1
                queue = queues[event.source_id]
                if len(queue) >= self._capacities[event.source_id]:
                    dropped.append(DroppedSample(
                        event.source_id, event.sequence, event.timestamp_ns
                    ))
                    continue
                queue.append(event)
                max_depth[event.source_id] = max(max_depth[event.source_id], len(queue))

        def choose_source() -> str | None:
            nonlocal last_round_robin_source
            if self._policy is ArbitrationPolicy.FIXED_PRIORITY:
                return next((sid for sid in self._source_ids if queues[sid]), None)
            count = len(self._source_ids)
            for offset in range(1, count + 1):
                index = (last_round_robin_source + offset) % count
                source_id = self._source_ids[index]
                if queues[source_id]:
                    last_round_robin_source = index
                    return source_id
            return None

        while event_index < len(arrivals) or service is not None or any(queues.values()):
            if service is not None and (
                event_index >= len(arrivals)
                or service[2] <= arrivals[event_index].timestamp_ns
            ):
                event, service_start, service_end = service
                now = service_end
                completed.append(SampleTiming(
                    source_id=event.source_id,
                    sequence=event.sequence,
                    arrival_ns=event.timestamp_ns,
                    service_start_ns=service_start,
                    service_end_ns=service_end,
                    queue_wait_ns=service_start - event.timestamp_ns,
                    service_ns=service_end - service_start,
                    end_to_end_ns=service_end - event.timestamp_ns,
                    deadline_missed=(
                        self._deadline_ns is not None
                        and service_end - event.timestamp_ns > self._deadline_ns
                    ),
                ))
                service = None
                # Admit arrivals at this exact timestamp before arbitration,
                # then immediately use the service resource if work is waiting.
                admit_through(now)
                next_source = choose_source()
                if next_source is not None:
                    next_event = queues[next_source].popleft()
                    next_finish = now + self._service_times[next_source]
                    service = (next_event, now, next_finish)
                continue

            if event_index < len(arrivals) and (
                service is None
                or arrivals[event_index].timestamp_ns < service[2]
            ):
                now = arrivals[event_index].timestamp_ns
                admit_through(now)
                if service is None:
                    source_id = choose_source()
                    if source_id is not None:
                        event = queues[source_id].popleft()
                        finish = now + self._service_times[source_id]
                        service = (event, now, finish)
                continue

            if service is None:
                source_id = choose_source()
                if source_id is not None:
                    event = queues[source_id].popleft()
                    finish = now + self._service_times[source_id]
                    service = (event, now, finish)
                    continue

            # Only reachable when the next event is a service completion.
            if service is not None:
                continue
            break

        metrics = []
        for source_id in self._source_ids:
            source_samples = [item for item in completed if item.source_id == source_id]
            source_drops = [item for item in dropped if item.source_id == source_id]
            service_starts = sorted(item.service_start_ns for item in source_samples)
            service_gaps = [
                later - earlier
                for earlier, later in zip(service_starts, service_starts[1:])
            ]
            metrics.append(SourceLatencyMetrics(
                source_id=source_id,
                arrivals=arrival_counts[source_id],
                completed=len(source_samples),
                dropped=len(source_drops),
                deadline_misses=sum(item.deadline_missed for item in source_samples),
                max_queue_depth=max_depth[source_id],
                max_queue_wait_ns=max(
                    (item.queue_wait_ns for item in source_samples), default=0
                ),
                max_end_to_end_ns=max(
                    (item.end_to_end_ns for item in source_samples), default=0
                ),
                first_service_start_ns=(service_starts[0] if service_starts else None),
                last_service_start_ns=(service_starts[-1] if service_starts else None),
                max_service_start_gap_ns=max(service_gaps, default=0),
            ))

        completed.sort(key=lambda item: (item.service_end_ns, item.source_id, item.sequence))
        dropped.sort(key=lambda item: (item.arrival_ns, item.source_id, item.sequence))
        return LatencySimulationResult(
            policy=self._policy,
            samples=tuple(completed),
            dropped_samples=tuple(dropped),
            source_metrics=tuple(metrics),
            max_queue_depth=max(max_depth.values(), default=0),
            max_queue_wait_ns=max(
                (item.queue_wait_ns for item in completed), default=0
            ),
            max_end_to_end_ns=max(
                (item.end_to_end_ns for item in completed), default=0
            ),
            makespan_ns=max(
                (item.service_end_ns for item in completed), default=start_ns
            ),
        )
