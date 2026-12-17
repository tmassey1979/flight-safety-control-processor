"""Offline environmental-awareness and separation-risk model.

This module consumes already-detected, abstract object observations. It does
not process radar waveforms, identify weapons, plan evasive maneuvers, or
produce flight/actuator commands.
"""
from dataclasses import dataclass
from enum import Enum
import math


class ObjectKind(str, Enum):
    AIRCRAFT = "aircraft"
    UNCREWED_AIRCRAFT = "uncrewed_aircraft"
    OBSTACLE = "obstacle"
    UNKNOWN = "unknown"


class AssessmentStatus(str, Enum):
    CLEAR = "clear"
    CAUTION = "caution"
    HAZARD = "hazard"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class ObjectObservation:
    track_id: str
    source_id: str
    kind: ObjectKind
    timestamp_ns: int
    relative_x_m: float
    relative_y_m: float
    relative_vx_mps: float
    relative_vy_mps: float
    confidence: float
    uncertainty_radius_m: float = 0.0


@dataclass(frozen=True)
class SeparationPolicy:
    max_age_ns: int
    prediction_horizon_s: float
    protected_radius_m: float
    minimum_confidence: float = 0.5

    def __post_init__(self):
        if self.max_age_ns < 0:
            raise ValueError("max_age_ns must be non-negative")
        if not math.isfinite(self.prediction_horizon_s) or self.prediction_horizon_s < 0:
            raise ValueError("prediction_horizon_s must be finite and non-negative")
        if not math.isfinite(self.protected_radius_m) or self.protected_radius_m <= 0:
            raise ValueError("protected_radius_m must be finite and positive")
        if not 0.0 <= self.minimum_confidence <= 1.0:
            raise ValueError("minimum_confidence must be between zero and one")


@dataclass(frozen=True)
class SeparationAssessment:
    track_id: str
    kind: ObjectKind
    status: AssessmentStatus
    reason: str
    time_to_closest_approach_s: float | None
    closest_approach_distance_m: float | None
    uncertainty_adjusted_distance_m: float | None


def _finite_observation(observation: ObjectObservation) -> bool:
    values = (
        observation.relative_x_m,
        observation.relative_y_m,
        observation.relative_vx_mps,
        observation.relative_vy_mps,
        observation.confidence,
        observation.uncertainty_radius_m,
    )
    return (
        bool(observation.track_id)
        and bool(observation.source_id)
        and observation.timestamp_ns >= 0
        and all(math.isfinite(value) for value in values)
        and 0.0 <= observation.confidence <= 1.0
        and observation.uncertainty_radius_m >= 0.0
    )


def assess_separation(
    observation: ObjectObservation,
    *,
    now_ns: int,
    policy: SeparationPolicy,
) -> SeparationAssessment:
    """Return a conservative abstract risk label; never a maneuver command."""
    def unavailable(reason: str) -> SeparationAssessment:
        return SeparationAssessment(
            observation.track_id,
            observation.kind,
            AssessmentStatus.UNAVAILABLE,
            reason,
            None,
            None,
            None,
        )

    if now_ns < 0 or not _finite_observation(observation):
        return unavailable("invalid_observation")
    if observation.timestamp_ns > now_ns:
        return unavailable("future_timestamp")
    if now_ns - observation.timestamp_ns > policy.max_age_ns:
        return unavailable("observation_stale")
    if observation.confidence < policy.minimum_confidence:
        return unavailable("confidence_below_threshold")

    rx = observation.relative_x_m
    ry = observation.relative_y_m
    vx = observation.relative_vx_mps
    vy = observation.relative_vy_mps
    speed_squared = vx * vx + vy * vy
    dot_product = rx * vx + ry * vy
    if not math.isfinite(speed_squared) or not math.isfinite(dot_product):
        return unavailable("non_finite_projection")

    if speed_squared == 0.0:
        time_to_cpa = 0.0
    else:
        projected = -dot_product / speed_squared
        if not math.isfinite(projected):
            return unavailable("non_finite_projection")
        time_to_cpa = min(max(projected, 0.0), policy.prediction_horizon_s)

    closest_x = rx + vx * time_to_cpa
    closest_y = ry + vy * time_to_cpa
    closest_distance = math.hypot(closest_x, closest_y)
    if not math.isfinite(closest_distance):
        return unavailable("non_finite_projection")
    adjusted_distance = max(
        0.0, closest_distance - observation.uncertainty_radius_m
    )

    if adjusted_distance <= policy.protected_radius_m:
        status = AssessmentStatus.HAZARD
        reason = "predicted_separation_within_protected_radius"
    elif adjusted_distance <= policy.protected_radius_m * 2.0:
        status = AssessmentStatus.CAUTION
        reason = "predicted_separation_near_protected_radius"
    else:
        status = AssessmentStatus.CLEAR
        reason = "predicted_separation_outside_caution_band"

    return SeparationAssessment(
        observation.track_id,
        observation.kind,
        status,
        reason,
        time_to_cpa,
        closest_distance,
        adjusted_distance,
    )


def assess_scene(
    observations: tuple[ObjectObservation, ...],
    *,
    now_ns: int,
    policy: SeparationPolicy,
) -> tuple[SeparationAssessment, ...]:
    """Assess a scene in stable track-ID order for deterministic replay."""
    return tuple(
        assess_separation(item, now_ns=now_ns, policy=policy)
        for item in sorted(observations, key=lambda value: value.track_id)
    )
