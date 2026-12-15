"""Dry-run-only output boundary. It cannot connect to hardware."""
from dataclasses import dataclass, field

from .contracts import DecisionKind, GovernorDecision


@dataclass
class MockOutputBoundary:
    """Records abstract authorization decisions; never emits actuator data."""

    records: list[GovernorDecision] = field(default_factory=list)

    def record(self, decision: GovernorDecision) -> bool:
        if decision.kind not in {DecisionKind.ACCEPT, DecisionKind.CONSTRAIN}:
            return False
        self.records.append(decision)
        return True
