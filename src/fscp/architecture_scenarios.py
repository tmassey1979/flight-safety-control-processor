"""Repeatable synthetic workload fixtures for FSCP topology trade studies.

All rates, service costs, capacities, and deadlines in this module are
normalized experiment inputs. They are not aircraft requirements, measured
hardware values, or proposed flight-control timing.
"""
from dataclasses import dataclass

from .latency_model import ArbitrationPolicy
from .memory_model import (
    MultiResourcePipelineSimulator,
    PipelineResource,
    PipelineSourceProfile,
)
from .rate_schedule import SourceRateProfile


@dataclass(frozen=True)
class ArchitectureScenario:
    name: str
    description: str
    simulator: MultiResourcePipelineSimulator
    source_ids: tuple[str, ...]


# Normalized event periods make contention patterns reproducible without
# implying real sensor rates. "critical" is a workload class label only.
_WORKLOADS = (
    ("inertial-a", 100),
    ("inertial-b", 100),
    ("air-data", 250),
    ("navigation", 1_000),
    ("supervisor", 100),
    ("operator-intent", 200),
    ("mission-ui", 500),
    ("logging", 50),
)


def _resource(resource_id: str, service: int, capacity: int = 8) -> PipelineResource:
    return PipelineResource(resource_id, capacity, service)


def _profiles(routes: dict[str, tuple[str, ...]]) -> tuple[PipelineSourceProfile, ...]:
    return tuple(
        PipelineSourceProfile(SourceRateProfile(source_id, period), routes[source_id])
        for source_id, period in _WORKLOADS
    )


def build_architecture_scenarios(
    *,
    policy: ArbitrationPolicy = ArbitrationPolicy.ROUND_ROBIN,
) -> tuple[ArchitectureScenario, ...]:
    """Build centralized, distributed, and hybrid candidates over identical work.

    Each route explicitly traverses ingress, compute, local/shared memory,
    DMA, and fabric service stages. Resource identifiers express modeled
    sharing only; they do not assert physical independence.
    """
    source_ids = tuple(source_id for source_id, _ in _WORKLOADS)

    centralized_routes = {
        source_id: (
            "ingress-shared",
            "compute-shared",
            "memory-shared",
            "dma-shared",
            "fabric-shared",
        )
        for source_id in source_ids
    }
    centralized_resources = (
        _resource("ingress-shared", 20),
        _resource("compute-shared", 35),
        _resource("memory-shared", 25),
        _resource("dma-shared", 20),
        _resource("fabric-shared", 15),
    )

    distributed_routes = {
        source_id: tuple(f"{stage}-{source_id}" for stage in
                         ("ingress", "compute", "memory", "dma", "fabric"))
        for source_id in source_ids
    }
    distributed_resources = tuple(
        _resource(f"{stage}-{source_id}", service)
        for source_id in source_ids
        for stage, service in (
            ("ingress", 20), ("compute", 35), ("memory", 25),
            ("dma", 20), ("fabric", 15),
        )
    )

    groups = {
        "inertial-a": "critical",
        "inertial-b": "critical",
        "air-data": "state",
        "navigation": "state",
        "supervisor": "supervisor",
        "operator-intent": "critical",
        "mission-ui": "background",
        "logging": "background",
    }
    hybrid_routes = {
        source_id: (
            f"ingress-{groups[source_id]}",
            f"compute-{groups[source_id]}",
            f"memory-{groups[source_id]}",
            f"dma-{groups[source_id]}",
            f"fabric-{groups[source_id]}",
        )
        for source_id in source_ids
    }
    hybrid_resources = tuple(
        _resource(f"{stage}-{group}", service)
        for group in ("critical", "state", "supervisor", "background")
        for stage, service in (
            ("ingress", 20), ("compute", 35), ("memory", 25),
            ("dma", 20), ("fabric", 15),
        )
    )

    definitions = (
        (
            "centralized",
            "All workloads serialize through shared ingress, compute, memory, DMA, and fabric resources.",
            centralized_routes,
            centralized_resources,
        ),
        (
            "distributed",
            "Each workload receives a dedicated modeled route and local resources.",
            distributed_routes,
            distributed_resources,
        ),
        (
            "hybrid",
            "Critical, state, supervisor, and background workload classes use separate modeled lanes.",
            hybrid_routes,
            hybrid_resources,
        ),
    )
    return tuple(
        ArchitectureScenario(
            name=name,
            description=description,
            simulator=MultiResourcePipelineSimulator(
                _profiles(routes), resources, policy=policy
            ),
            source_ids=source_ids,
        )
        for name, description, routes, resources in definitions
    )
