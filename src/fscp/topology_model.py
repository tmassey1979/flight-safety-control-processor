"""Compare independent service-resource topologies using offline synthetic workloads.

This module composes the single-resource simulator. Each resource runs an
independent copy of the same deterministic event model; sources assigned to
one resource arbitrate only with other sources assigned to that resource.
There is no hardware I/O or aircraft-control behavior.
"""
from dataclasses import dataclass

from .latency_model import (
    ArbitrationPolicy,
    DeterministicLatencySimulator,
    DroppedSample,
    LatencySimulationResult,
    SampleTiming,
    SourceLatencyMetrics,
)
from .rate_schedule import SourceRateProfile


@dataclass(frozen=True)
class TopologyLatencySimulationResult:
    policy: ArbitrationPolicy
    resource_assignments: tuple[tuple[str, str], ...]
    resource_results: tuple[tuple[str, LatencySimulationResult], ...]
    samples: tuple[SampleTiming, ...]
    dropped_samples: tuple[DroppedSample, ...]
    source_metrics: tuple[SourceLatencyMetrics, ...]
    resource_count: int
    max_queue_depth: int
    max_queue_wait_ns: int
    max_end_to_end_ns: int
    makespan_ns: int


class ResourceTopologyLatencySimulator:
    """Run bounded source queues over explicitly assigned independent resources.

    A resource is a modeled service lane, not a claim about a particular FPGA
    bus, DMA engine, processor, or physical implementation. Service is
    non-preemptive within each lane. Different lanes progress independently.
    """

    def __init__(
        self,
        profiles: tuple[SourceRateProfile, ...],
        *,
        capacities: dict[str, int],
        service_time_ns: dict[str, int],
        resource_by_source: dict[str, str],
        policy: ArbitrationPolicy = ArbitrationPolicy.ROUND_ROBIN,
        deadline_ns: int | None = None,
    ):
        if not profiles:
            raise ValueError("at least one source profile is required")
        source_ids = tuple(profile.source_id for profile in profiles)
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("source identifiers must be unique")
        expected = set(source_ids)
        if set(resource_by_source) != expected:
            raise ValueError("resource_by_source must specify every source exactly once")
        if any(not isinstance(value, str) or not value.strip()
               for value in resource_by_source.values()):
            raise ValueError("resource identifiers must be non-empty strings")
        if set(capacities) != expected:
            raise ValueError("capacities must specify every source exactly once")
        if set(service_time_ns) != expected:
            raise ValueError("service_time_ns must specify every source exactly once")
        try:
            self._policy = ArbitrationPolicy(policy)
        except ValueError as exc:
            raise ValueError("unsupported arbitration policy") from exc

        self._profiles = tuple(profiles)
        self._source_ids = source_ids
        self._capacities = dict(capacities)
        self._service_times = dict(service_time_ns)
        self._resource_by_source = dict(resource_by_source)
        self._deadline_ns = deadline_ns

        # Validate numeric configuration using the established single-lane model.
        DeterministicLatencySimulator(
            self._profiles,
            capacities=self._capacities,
            service_time_ns=self._service_times,
            policy=self._policy,
            deadline_ns=self._deadline_ns,
        )

    def run(self, *, start_ns: int, end_ns: int) -> TopologyLatencySimulationResult:
        resource_ids = tuple(dict.fromkeys(
            self._resource_by_source[source_id] for source_id in self._source_ids
        ))
        resource_results = []
        for resource_id in resource_ids:
            lane_profiles = tuple(
                profile for profile in self._profiles
                if self._resource_by_source[profile.source_id] == resource_id
            )
            lane_ids = {profile.source_id for profile in lane_profiles}
            lane = DeterministicLatencySimulator(
                lane_profiles,
                capacities={sid: self._capacities[sid] for sid in lane_ids},
                service_time_ns={sid: self._service_times[sid] for sid in lane_ids},
                policy=self._policy,
                deadline_ns=self._deadline_ns,
            ).run(start_ns=start_ns, end_ns=end_ns)
            resource_results.append((resource_id, lane))

        results = tuple(result for _, result in resource_results)
        samples = tuple(sorted(
            (sample for result in results for sample in result.samples),
            key=lambda item: (item.service_end_ns, item.source_id, item.sequence),
        ))
        dropped = tuple(sorted(
            (sample for result in results for sample in result.dropped_samples),
            key=lambda item: (item.arrival_ns, item.source_id, item.sequence),
        ))
        metrics_by_source = {
            metric.source_id: metric
            for result in results for metric in result.source_metrics
        }
        metrics = tuple(metrics_by_source[sid] for sid in self._source_ids)

        return TopologyLatencySimulationResult(
            policy=self._policy,
            resource_assignments=tuple(
                (sid, self._resource_by_source[sid]) for sid in self._source_ids
            ),
            resource_results=tuple(resource_results),
            samples=samples,
            dropped_samples=dropped,
            source_metrics=metrics,
            resource_count=len(resource_ids),
            max_queue_depth=max(
                (result.max_queue_depth for result in results), default=0
            ),
            max_queue_wait_ns=max(
                (result.max_queue_wait_ns for result in results), default=0
            ),
            max_end_to_end_ns=max(
                (result.max_end_to_end_ns for result in results), default=0
            ),
            makespan_ns=max(
                (result.makespan_ns for result in results), default=start_ns
            ),
        )
