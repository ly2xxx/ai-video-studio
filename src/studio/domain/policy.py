"""What policy is asked, what it answers, and what a person decided."""

from decimal import Decimal
from typing import Annotated, Self

from pydantic import Field, model_validator

from studio.domain.base import DomainModel, ScriptVersion, Text, UsdAmount, UtcTime
from studio.domain.enums import ApprovalDecision
from studio.domain.script import FilmScript


class VideoModelConfig(DomainModel):
    """The video model a run renders with. It is part of every scene's idempotency key."""

    profile: Text
    provider: Text
    model: Text
    resolution: Text
    cost_per_second_usd: UsdAmount
    clip_seconds: tuple[Annotated[int, Field(ge=1)], ...] = ()
    """The only lengths this model makes. Empty when it makes any."""

    def paid_seconds(self, wanted: int) -> int:
        """The shortest clip that is long enough, or else the longest there is. That one is made, and paid."""
        long_enough = [seconds for seconds in self.clip_seconds if seconds >= wanted]
        return min(long_enough, default=max(self.clip_seconds, default=wanted))


class PolicyInput(DomainModel):
    run_id: Text
    script: FilmScript
    video_model: VideoModelConfig
    auto_approve_script: bool

    @property
    def estimated_render_cost_usd(self) -> Decimal:
        seconds = sum(self.video_model.paid_seconds(scene.duration_seconds) for scene in self.script.scenes)
        return seconds * self.video_model.cost_per_second_usd


class PolicyViolation(DomainModel):
    rule: Text
    message: Text


class PolicyDecision(DomainModel):
    allow: bool
    violations: tuple[PolicyViolation, ...]
    policy_version: Text
    estimated_render_cost_usd: UsdAmount

    @model_validator(mode="after")
    def _allow_matches_violations(self) -> Self:
        if self.allow == bool(self.violations):
            raise ValueError("allow must be true exactly when there are no violations")
        return self


class ApprovalGrant(DomainModel):
    """Who decided on one version of a script. A rejection says why."""

    run_id: Text
    script_version: ScriptVersion
    decision: ApprovalDecision
    actor: Text
    reason: Text | None = None
    decided_at: UtcTime

    @model_validator(mode="after")
    def _rejection_has_reason(self) -> Self:
        if self.decision is ApprovalDecision.REJECTED and self.reason is None:
            raise ValueError("a rejection needs a reason")
        return self
