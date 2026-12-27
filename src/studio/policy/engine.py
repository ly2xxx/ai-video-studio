"""What the workflow knows about policy. An OPA sidecar can take this place without a change to the workflow."""

from typing import Protocol

from studio.domain import PolicyDecision, PolicyInput


class PolicyEngine(Protocol):
    def evaluate(self, policy_input: PolicyInput) -> PolicyDecision: ...
