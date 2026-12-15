import unittest

from fscp.contracts import (
    DataValidity,
    DecisionKind,
    HealthStatus,
    IntentRequest,
    PolicyAssessment,
    StateSnapshot,
)
from fscp.governor import evaluate_request
from fscp.mock_boundary import MockOutputBoundary


class GovernorContractTests(unittest.TestCase):
    def setUp(self):
        self.request = IntentRequest("req-1", 1_000, "abstract operator intent")
        self.state = StateSnapshot(7, 1_000, DataValidity.VALID, "nominal")
        self.assessment = PolicyAssessment(True, False, "policy_permitted")
        self.health = HealthStatus(True, True, "healthy")

    def decide(self, **overrides):
        values = {
            "request": self.request,
            "state": self.state,
            "assessment": self.assessment,
            "health": self.health,
            "now_ns": 2_000,
            "max_state_age_ns": 2_000,
        }
        values.update(overrides)
        return evaluate_request(**values)

    def test_permitted_request_is_accepted(self):
        self.assertEqual(self.decide().kind, DecisionKind.ACCEPT)

    def test_policy_constraint_is_preserved(self):
        assessment = PolicyAssessment(True, True, "policy_constrained")
        self.assertEqual(self.decide(assessment=assessment).kind, DecisionKind.CONSTRAIN)

    def test_policy_rejection_fails_closed(self):
        assessment = PolicyAssessment(False, False, "policy_denied")
        self.assertEqual(self.decide(assessment=assessment).kind, DecisionKind.REJECT)

    def test_invalid_state_does_not_get_accepted(self):
        state = StateSnapshot(7, 1_000, DataValidity.INVALID, "unknown")
        self.assertEqual(self.decide(state=state).kind, DecisionKind.DEGRADED_RESPONSE)

    def test_stale_state_does_not_get_accepted(self):
        self.assertEqual(
            self.decide(now_ns=10_000, max_state_age_ns=100).kind,
            DecisionKind.DEGRADED_RESPONSE,
        )

    def test_unhealthy_supervisor_rejects(self):
        health = HealthStatus(False, True, "supervisor fault")
        self.assertEqual(self.decide(health=health).kind, DecisionKind.REJECT)

    def test_deadline_miss_requests_degraded_response(self):
        health = HealthStatus(True, False, "deadline missed")
        self.assertEqual(self.decide(health=health).kind, DecisionKind.DEGRADED_RESPONSE)

    def test_mock_boundary_records_only_authorized_decisions(self):
        boundary = MockOutputBoundary()
        accepted = self.decide()
        rejected = self.decide(assessment=PolicyAssessment(False, False, "denied"))
        self.assertTrue(boundary.record(accepted))
        self.assertFalse(boundary.record(rejected))
        self.assertEqual(boundary.records, [accepted])


if __name__ == "__main__":
    unittest.main()
