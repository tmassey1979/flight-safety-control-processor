"""Typed message contracts for the offline FSCP architecture model."""
from dataclasses import dataclass
from enum import Enum


class DataValidity(str, Enum):
    VALID = "valid"
    DEGRADED = "degraded"
    STALE = "stale"
    MISSING = "missing"
    INVALID = "invalid"


class DecisionKind(str, Enum):
    ACCEPT = "accept"
    CONSTRAIN = "constrain"
    REJECT = "reject"
    DEGRADED_RESPONSE = "degraded_response"


@dataclass(frozen=True)
class StateSnapshot:
    sequence: int
    timestamp_ns: int
    validity: DataValidity
    confidence_label: str


@dataclass(frozen=True)
class IntentRequest:
    request_id: str
    created_at_ns: int
    description: str


@dataclass(frozen=True)
class PolicyAssessment:
    """Abstract result from a separately specified policy model.

    This is deliberately not a flight-envelope implementation. Tests supply
    the assessment so this package can verify decision plumbing and guards.
    """
    permitted: bool
    constrained: bool
    reason_code: str


@dataclass(frozen=True)
class GovernorDecision:
    request_id: str
    state_sequence: int
    kind: DecisionKind
    reason_code: str
    decided_at_ns: int


@dataclass(frozen=True)
class HealthStatus:
    supervisor_healthy: bool
    deadline_met: bool
    detail: str
