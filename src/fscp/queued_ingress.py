"""Bounded per-source ingress queues for the offline FSCP model.

This is a deterministic software model, not an FPGA implementation. Overflow
is explicit and latched; no sample is silently overwritten or evicted.
"""
from collections import deque
from dataclasses import dataclass
from enum import Enum

from .sensor_fabric import (
    FabricSnapshot,
    FabricValidity,
    SampleStatus,
    SensorFabric,
    SensorSample,
)


class EnqueueStatus(str, Enum):
    QUEUED = "queued"
    UNKNOWN_SOURCE = "unknown_source"
    OVERFLOW = "overflow"


@dataclass(frozen=True)
class QueueMetrics:
    source_id: str
    capacity: int
    depth: int
    high_watermark: int
    accepted_count: int
    overflow_count: int
    overflow_latched: bool


@dataclass(frozen=True)
class DrainResult:
    source_id: str
    processed_count: int
    sample_results: tuple[SampleStatus, ...]
    remaining_depth: int


@dataclass(frozen=True)
class QueuedFabricSnapshot:
    fabric: FabricSnapshot
    queues: tuple[QueueMetrics, ...]
    overflow_sources: tuple[str, ...]
    validity: FabricValidity


class BoundedSensorIngress:
    """Owns one FIFO per source and feeds samples to a sensor fabric."""

    def __init__(
        self,
        fabric: SensorFabric,
        *,
        capacities: dict[str, int],
    ):
        configured = set(fabric.configured_sources)
        if set(capacities) != configured:
            raise ValueError("capacities must specify every configured source exactly once")
        if any(not isinstance(size, int) or size <= 0 for size in capacities.values()):
            raise ValueError("every queue capacity must be a positive integer")

        self._fabric = fabric
        self._queues = {
            source_id: deque(maxlen=None) for source_id in fabric.configured_sources
        }
        self._capacities = dict(capacities)
        self._high_watermarks = {source_id: 0 for source_id in configured}
        self._accepted_counts = {source_id: 0 for source_id in configured}
        self._overflow_counts = {source_id: 0 for source_id in configured}
        self._overflow_latched: set[str] = set()

    def enqueue(self, sample: SensorSample) -> EnqueueStatus:
        queue = self._queues.get(sample.source_id)
        if queue is None:
            return EnqueueStatus.UNKNOWN_SOURCE
        if len(queue) >= self._capacities[sample.source_id]:
            self._overflow_counts[sample.source_id] += 1
            self._overflow_latched.add(sample.source_id)
            return EnqueueStatus.OVERFLOW

        queue.append(sample)
        self._accepted_counts[sample.source_id] += 1
        self._high_watermarks[sample.source_id] = max(
            self._high_watermarks[sample.source_id], len(queue)
        )
        return EnqueueStatus.QUEUED

    def drain(
        self,
        source_id: str,
        *,
        now_ns: int,
        max_items: int,
    ) -> DrainResult:
        if source_id not in self._queues:
            raise KeyError(f"unknown sensor source: {source_id}")
        if not isinstance(max_items, int) or max_items <= 0:
            raise ValueError("max_items must be a positive integer")

        queue = self._queues[source_id]
        results = []
        while queue and len(results) < max_items:
            sample = queue.popleft()
            results.append(self._fabric.ingest(sample, now_ns=now_ns))

        return DrainResult(source_id, len(results), tuple(results), len(queue))

    def metrics(self) -> tuple[QueueMetrics, ...]:
        return tuple(
            QueueMetrics(
                source_id=source_id,
                capacity=self._capacities[source_id],
                depth=len(self._queues[source_id]),
                high_watermark=self._high_watermarks[source_id],
                accepted_count=self._accepted_counts[source_id],
                overflow_count=self._overflow_counts[source_id],
                overflow_latched=source_id in self._overflow_latched,
            )
            for source_id in self._queues
        )

    def snapshot(self, *, now_ns: int) -> QueuedFabricSnapshot:
        fabric_snapshot = self._fabric.snapshot(now_ns=now_ns)
        overflow_sources = tuple(sorted(self._overflow_latched))
        validity = fabric_snapshot.validity
        if overflow_sources and validity is not FabricValidity.INVALID:
            validity = FabricValidity.DEGRADED

        return QueuedFabricSnapshot(
            fabric=fabric_snapshot,
            queues=self.metrics(),
            overflow_sources=overflow_sources,
            validity=validity,
        )
