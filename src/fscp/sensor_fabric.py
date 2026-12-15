"""Deterministic, non-actuating sensor-ingress model for FSCP.

This module models metadata validation and coherent snapshot assembly only.
It does not decode real sensors or implement flight-control behavior.
"""
from dataclasses import dataclass
from enum import Enum


class SampleStatus(str, Enum):
    ACCEPTED = "accepted"
    UNKNOWN_SOURCE = "unknown_source"
    INTEGRITY_FAILURE = "integrity_failure"
    FUTURE_TIMESTAMP = "future_timestamp"
    DUPLICATE_SEQUENCE = "duplicate_sequence"
    OUT_OF_ORDER_SEQUENCE = "out_of_order_sequence"
    TIMESTAMP_REGRESSION = "timestamp_regression"


class SourceValidity(str, Enum):
    VALID = "valid"
    MISSING = "missing"
    STALE = "stale"
    INVALID = "invalid"


class FabricValidity(str, Enum):
    VALID = "valid"
    DEGRADED = "degraded"
    INVALID = "invalid"


@dataclass(frozen=True)
class SensorPolicy:
    source_id: str
    max_age_ns: int

    def __post_init__(self):
        if not self.source_id:
            raise ValueError("source_id must not be empty")
        if self.max_age_ns < 0:
            raise ValueError("max_age_ns must be non-negative")


@dataclass(frozen=True)
class SensorSample:
    source_id: str
    sequence: int
    timestamp_ns: int
    payload_version: int
    payload_digest: str
    integrity_ok: bool


@dataclass(frozen=True)
class SourceObservation:
    source_id: str
    validity: SourceValidity
    sequence: int | None
    timestamp_ns: int | None
    age_ns: int | None
    reason: str
    missing_sequence_count: int = 0


@dataclass(frozen=True)
class FabricSnapshot:
    created_at_ns: int
    validity: FabricValidity
    observations: tuple[SourceObservation, ...]
    max_timestamp_skew_ns: int | None


class SensorFabric:
    """Tracks the latest accepted sample for each configured source."""

    def __init__(self, policies: tuple[SensorPolicy, ...], *, max_skew_ns: int):
        if not policies:
            raise ValueError("at least one sensor source is required")
        if max_skew_ns < 0:
            raise ValueError("max_skew_ns must be non-negative")
        ids = [policy.source_id for policy in policies]
        if len(ids) != len(set(ids)):
            raise ValueError("sensor source identifiers must be unique")
        self._policies = {policy.source_id: policy for policy in policies}
        self._max_skew_ns = max_skew_ns
        self._latest: dict[str, SensorSample] = {}
        self._gap_pending: set[str] = set()
        self._missing_sequence_count: dict[str, int] = {source_id: 0 for source_id in ids}

    @property
    def configured_sources(self) -> tuple[str, ...]:
        return tuple(self._policies)

    def ingest(self, sample: SensorSample, *, now_ns: int) -> SampleStatus:
        if now_ns < 0:
            raise ValueError("now_ns must be non-negative")
        policy = self._policies.get(sample.source_id)
        if policy is None:
            return SampleStatus.UNKNOWN_SOURCE
        if not sample.integrity_ok or not sample.payload_digest:
            return SampleStatus.INTEGRITY_FAILURE
        if sample.sequence < 0 or sample.timestamp_ns < 0 or sample.payload_version < 1:
            return SampleStatus.INTEGRITY_FAILURE
        if sample.timestamp_ns > now_ns:
            return SampleStatus.FUTURE_TIMESTAMP

        previous = self._latest.get(sample.source_id)
        if previous is not None:
            if sample.sequence == previous.sequence:
                return SampleStatus.DUPLICATE_SEQUENCE
            if sample.sequence < previous.sequence:
                return SampleStatus.OUT_OF_ORDER_SEQUENCE
            if sample.timestamp_ns < previous.timestamp_ns:
                return SampleStatus.TIMESTAMP_REGRESSION
            gap = sample.sequence - previous.sequence - 1
            if gap > 0:
                self._gap_pending.add(sample.source_id)
                self._missing_sequence_count[sample.source_id] += gap
            else:
                self._gap_pending.discard(sample.source_id)

        self._latest[sample.source_id] = sample
        return SampleStatus.ACCEPTED

    def snapshot(self, *, now_ns: int) -> FabricSnapshot:
        if now_ns < 0:
            raise ValueError("now_ns must be non-negative")

        observations = []
        for source_id, policy in self._policies.items():
            sample = self._latest.get(source_id)
            if sample is None:
                observations.append(SourceObservation(
                    source_id, SourceValidity.MISSING, None, None, None,
                    "no_accepted_sample",
                ))
                continue

            age = now_ns - sample.timestamp_ns
            if age < 0:
                validity, reason = SourceValidity.INVALID, "future_timestamp"
            elif age > policy.max_age_ns:
                validity, reason = SourceValidity.STALE, "sample_too_old"
            else:
                validity, reason = SourceValidity.VALID, "fresh"
                if source_id in self._gap_pending:
                    reason = "sequence_gap_detected"

            observations.append(SourceObservation(
                source_id, validity, sample.sequence, sample.timestamp_ns,
                age, reason, self._missing_sequence_count[source_id],
            ))

        valid_observations = [
            item for item in observations if item.validity is SourceValidity.VALID
        ]
        skew = None
        if len(valid_observations) >= 2:
            times = [item.timestamp_ns for item in valid_observations]
            skew = max(times) - min(times)

        if any(item.validity is SourceValidity.INVALID for item in observations):
            overall = FabricValidity.INVALID
        elif any(item.validity is not SourceValidity.VALID for item in observations):
            overall = FabricValidity.DEGRADED
        elif any(item.source_id in self._gap_pending for item in observations):
            overall = FabricValidity.DEGRADED
        elif skew is not None and skew > self._max_skew_ns:
            overall = FabricValidity.DEGRADED
            observations = [
                SourceObservation(
                    item.source_id, item.validity, item.sequence,
                    item.timestamp_ns, item.age_ns,
                    "snapshot_timestamp_skew" if item.validity is SourceValidity.VALID else item.reason,
                    item.missing_sequence_count,
                )
                for item in observations
            ]
        else:
            overall = FabricValidity.VALID

        return FabricSnapshot(now_ns, overall, tuple(observations), skew)
