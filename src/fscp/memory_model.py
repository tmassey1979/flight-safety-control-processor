"""Deterministic multi-stage compute/memory/interconnect contention model.

Offline synthetic architecture model only. No hardware I/O or control behavior.
"""
from collections import deque
from dataclasses import dataclass, field

from .latency_model import ArbitrationPolicy
from .rate_schedule import DeterministicRateSchedule, SourceRateProfile


@dataclass(frozen=True)
class PipelineSourceProfile:
    rate: SourceRateProfile
    route: tuple[str, ...]

    def __post_init__(self):
        if not self.route or any(not isinstance(item, str) or not item.strip()
                                 for item in self.route):
            raise ValueError("each source route must contain non-empty resource IDs")


@dataclass(frozen=True)
class PipelineResource:
    resource_id: str
    queue_capacity: int
    service_time_ns: int

    def __post_init__(self):
        if not isinstance(self.resource_id, str) or not self.resource_id.strip():
            raise ValueError("resource_id must be a non-empty string")
        if type(self.queue_capacity) is not int or self.queue_capacity <= 0:
            raise ValueError("queue_capacity must be a positive integer")
        if type(self.service_time_ns) is not int or self.service_time_ns <= 0:
            raise ValueError("service_time_ns must be a positive integer")


@dataclass(frozen=True)
class StageTiming:
    resource_id: str
    source_id: str
    sequence: int
    arrival_ns: int
    service_start_ns: int
    service_end_ns: int
    queue_wait_ns: int
    service_ns: int


@dataclass(frozen=True)
class PipelineDrop:
    resource_id: str
    source_id: str
    sequence: int
    original_arrival_ns: int
    dropped_at_ns: int
    reason: str = "queue_capacity"


@dataclass(frozen=True)
class PipelineSourceMetrics:
    source_id: str
    arrivals: int
    completed: int
    dropped: int
    deadline_misses: int
    max_end_to_end_ns: int
    max_total_queue_wait_ns: int


@dataclass(frozen=True)
class PipelineResourceMetrics:
    resource_id: str
    completed_stages: int
    dropped_transfers: int
    max_queue_depth: int
    max_queue_wait_ns: int
    busy_time_ns: int
    utilization_ppm: int


@dataclass(frozen=True)
class PipelineSimulationResult:
    policy: ArbitrationPolicy
    stage_timings: tuple[StageTiming, ...]
    drops: tuple[PipelineDrop, ...]
    source_metrics: tuple[PipelineSourceMetrics, ...]
    resource_metrics: tuple[PipelineResourceMetrics, ...]
    makespan_ns: int
    total_arrivals: int
    total_completed: int
    total_dropped: int
    total_deadline_misses: int


@dataclass
class _Job:
    source_id: str
    sequence: int
    original_arrival_ns: int
    route: tuple[str, ...]
    stage_index: int = 0
    stage_arrival_ns: int = 0
    queue_wait_total_ns: int = 0
    stage_timings: list[StageTiming] = field(default_factory=list)


@dataclass
class _ResourceState:
    config: PipelineResource
    queues: dict[str, deque]
    busy_job: _Job | None = None
    service_start_ns: int = 0
    service_end_ns: int = 0
    last_round_robin_source: int = -1
    max_queue_depth: int = 0
    max_queue_wait_ns: int = 0
    busy_time_ns: int = 0
    completed_stages: int = 0
    dropped_transfers: int = 0


class MultiResourcePipelineSimulator:
    """Simulate source -> compute/memory/link stages with bounded resource queues.

    Each resource is a single non-preemptive service lane. Queue capacity counts
    waiting jobs, excluding the job in service. Resources operate concurrently.
    Completed stages enqueue into the next route resource; a full destination
    queue drops that transfer explicitly. All durations are synthetic integers.
    """

    def __init__(
        self,
        profiles: tuple[PipelineSourceProfile, ...],
        resources: tuple[PipelineResource, ...],
        *,
        policy: ArbitrationPolicy = ArbitrationPolicy.ROUND_ROBIN,
        deadline_ns: int | None = None,
    ):
        if not profiles:
            raise ValueError("at least one source profile is required")
        if not resources:
            raise ValueError("at least one resource is required")
        source_ids = tuple(item.rate.source_id for item in profiles)
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("source identifiers must be unique")
        resource_ids = tuple(item.resource_id for item in resources)
        if len(resource_ids) != len(set(resource_ids)):
            raise ValueError("resource identifiers must be unique")
        known = set(resource_ids)
        for profile in profiles:
            unknown = set(profile.route) - known
            if unknown:
                raise ValueError(
                    f"source {profile.rate.source_id} route has unknown resources: "
                    + ", ".join(sorted(unknown))
                )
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
        self._resources = tuple(resources)
        self._deadline_ns = deadline_ns

    def run(self, *, start_ns: int, end_ns: int) -> PipelineSimulationResult:
        if type(start_ns) is not int or type(end_ns) is not int:
            raise ValueError("simulation bounds must be integers")
        if start_ns < 0 or end_ns < start_ns:
            raise ValueError("invalid simulation interval")

        schedule = DeterministicRateSchedule(
            tuple(profile.rate for profile in self._profiles)
        )
        arrivals = schedule.events_between(start_ns, end_ns)
        source_profile = {item.rate.source_id: item for item in self._profiles}
        source_order = {source_id: i for i, source_id in enumerate(self._source_ids)}
        states = {
            config.resource_id: _ResourceState(
                config=config,
                queues={source_id: deque() for source_id in self._source_ids},
            )
            for config in self._resources
        }
        arrival_counts = {sid: 0 for sid in self._source_ids}
        completed_jobs = {sid: [] for sid in self._source_ids}
        dropped_jobs = {sid: 0 for sid in self._source_ids}
        stage_timings = []
        drops = []
        event_index = 0
        now = start_ns

        def waiting_count(state):
            return sum(len(queue) for queue in state.queues.values())

        def drop(job, resource_id, timestamp):
            state = states[resource_id]
            state.dropped_transfers += 1
            dropped_jobs[job.source_id] += 1
            drops.append(PipelineDrop(
                resource_id=resource_id,
                source_id=job.source_id,
                sequence=job.sequence,
                original_arrival_ns=job.original_arrival_ns,
                dropped_at_ns=timestamp,
            ))

        def enqueue(job, resource_id, timestamp):
            state = states[resource_id]
            if waiting_count(state) >= state.config.queue_capacity:
                drop(job, resource_id, timestamp)
                return
            job.stage_arrival_ns = timestamp
            state.queues[job.source_id].append(job)
            state.max_queue_depth = max(
                state.max_queue_depth, waiting_count(state)
            )

        def choose_source(state):
            available = [
                sid for sid in self._source_ids if state.queues[sid]
            ]
            if not available:
                return None
            if self._policy is ArbitrationPolicy.FIXED_PRIORITY:
                return available[0]
            count = len(self._source_ids)
            for offset in range(1, count + 1):
                index = (state.last_round_robin_source + offset) % count
                sid = self._source_ids[index]
                if state.queues[sid]:
                    state.last_round_robin_source = index
                    return sid
            return None

        while True:
            next_completion = min(
                (state.service_end_ns for state in states.values()
                 if state.busy_job is not None),
                default=None,
            )
            next_arrival = (
                arrivals[event_index].timestamp_ns
                if event_index < len(arrivals) else None
            )
            candidates = [
                value for value in (next_completion, next_arrival)
                if value is not None
            ]
            if not candidates:
                break
            now = min(candidates)

            # Complete all work at this timestamp before dispatching any lane.
            for resource_id, state in states.items():
                if state.busy_job is None or state.service_end_ns != now:
                    continue
                job = state.busy_job
                timing = StageTiming(
                    resource_id=resource_id,
                    source_id=job.source_id,
                    sequence=job.sequence,
                    arrival_ns=job.stage_arrival_ns,
                    service_start_ns=state.service_start_ns,
                    service_end_ns=now,
                    queue_wait_ns=state.service_start_ns - job.stage_arrival_ns,
                    service_ns=now - state.service_start_ns,
                )
                job.stage_timings.append(timing)
                stage_timings.append(timing)
                state.completed_stages += 1
                state.busy_time_ns += timing.service_ns
                state.max_queue_wait_ns = max(
                    state.max_queue_wait_ns, timing.queue_wait_ns
                )
                state.busy_job = None
                job.stage_index += 1
                if job.stage_index == len(job.route):
                    completed_jobs[job.source_id].append(job)
                else:
                    enqueue(job, job.route[job.stage_index], now)

            # New source events at this exact timestamp are admitted next.
            while (event_index < len(arrivals)
                   and arrivals[event_index].timestamp_ns == now):
                event = arrivals[event_index]
                event_index += 1
                arrival_counts[event.source_id] += 1
                profile = source_profile[event.source_id]
                job = _Job(
                    source_id=event.source_id,
                    sequence=event.sequence,
                    original_arrival_ns=now,
                    route=profile.route,
                )
                enqueue(job, job.route[0], now)

            # Dispatch every idle resource in stable configuration order.
            for resource_id, state in states.items():
                if state.busy_job is not None:
                    continue
                source_id = choose_source(state)
                if source_id is None:
                    continue
                job = state.queues[source_id].popleft()
                state.busy_job = job
                state.service_start_ns = now
                state.service_end_ns = now + state.config.service_time_ns

        # All generated work is drained, including work finishing after end_ns.
        final_time = max(
            (job.stage_timings[-1].service_end_ns
             for jobs in completed_jobs.values() for job in jobs),
            default=start_ns,
        )
        for state in states.values():
            if state.busy_job is not None or waiting_count(state):
                raise RuntimeError("simulation ended with undrained resource work")

        source_metrics = []
        for source_id in self._source_ids:
            jobs = completed_jobs[source_id]
            source_metrics.append(PipelineSourceMetrics(
                source_id=source_id,
                arrivals=arrival_counts[source_id],
                completed=len(jobs),
                dropped=dropped_jobs[source_id],
                deadline_misses=sum(
                    self._deadline_ns is not None
                    and job.stage_timings[-1].service_end_ns
                    - job.original_arrival_ns > self._deadline_ns
                    for job in jobs
                ),
                max_end_to_end_ns=max(
                    (job.stage_timings[-1].service_end_ns
                     - job.original_arrival_ns for job in jobs),
                    default=0,
                ),
                max_total_queue_wait_ns=max(
                    (sum(item.queue_wait_ns for item in job.stage_timings)
                     for job in jobs),
                    default=0,
                ),
            ))

        makespan = max(
            (timing.service_end_ns for timing in stage_timings),
            default=start_ns,
        )
        duration = max(1, makespan - start_ns)
        resource_metrics = tuple(
            PipelineResourceMetrics(
                resource_id=resource_id,
                completed_stages=state.completed_stages,
                dropped_transfers=state.dropped_transfers,
                max_queue_depth=state.max_queue_depth,
                max_queue_wait_ns=state.max_queue_wait_ns,
                busy_time_ns=state.busy_time_ns,
                utilization_ppm=min(
                    1_000_000, state.busy_time_ns * 1_000_000 // duration
                ),
            )
            for resource_id, state in states.items()
        )
        stage_timings.sort(key=lambda item: (
            item.service_end_ns, item.resource_id, item.source_id, item.sequence
        ))
        drops.sort(key=lambda item: (
            item.dropped_at_ns, item.resource_id, item.source_id, item.sequence
        ))
        return PipelineSimulationResult(
            policy=self._policy,
            stage_timings=tuple(stage_timings),
            drops=tuple(drops),
            source_metrics=tuple(source_metrics),
            resource_metrics=resource_metrics,
            makespan_ns=makespan,
            total_arrivals=sum(arrival_counts.values()),
            total_completed=sum(len(jobs) for jobs in completed_jobs.values()),
            total_dropped=len(drops),
            total_deadline_misses=sum(
                metric.deadline_misses for metric in source_metrics
            ),
        )
