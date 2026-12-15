"""Abstract command-governor decision plumbing; no aircraft control logic."""
from .contracts import (
    DataValidity,
    DecisionKind,
    GovernorDecision,
    HealthStatus,
    IntentRequest,
    PolicyAssessment,
    StateSnapshot,
)


def evaluate_request(
    request: IntentRequest,
    state: StateSnapshot,
    assessment: PolicyAssessment,
    health: HealthStatus,
    *,
    now_ns: int,
    max_state_age_ns: int,
) -> GovernorDecision:
    """Return a fail-closed abstract decision.

    The policy assessment is injected by the caller; this function does not
    calculate flight envelopes, dynamics, actuator outputs, or control laws.
    """
    if not health.supervisor_healthy:
        kind, reason = DecisionKind.REJECT, "supervisor_unhealthy"
    elif not health.deadline_met:
        kind, reason = DecisionKind.DEGRADED_RESPONSE, "deadline_missed"
    elif state.validity is not DataValidity.VALID:
        kind, reason = DecisionKind.DEGRADED_RESPONSE, f"state_{state.validity.value}"
    elif now_ns < state.timestamp_ns:
        kind, reason = DecisionKind.REJECT, "state_timestamp_in_future"
    elif now_ns - state.timestamp_ns > max_state_age_ns:
        kind, reason = DecisionKind.DEGRADED_RESPONSE, "state_stale"
    elif not assessment.reason_code:
        kind, reason = DecisionKind.REJECT, "missing_policy_reason"
    elif not assessment.permitted:
        kind, reason = DecisionKind.REJECT, assessment.reason_code
    elif assessment.constrained:
        kind, reason = DecisionKind.CONSTRAIN, assessment.reason_code
    else:
        kind, reason = DecisionKind.ACCEPT, assessment.reason_code

    return GovernorDecision(
        request_id=request.request_id,
        state_sequence=state.sequence,
        kind=kind,
        reason_code=reason,
        decided_at_ns=now_ns,
    )
