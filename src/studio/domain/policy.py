"""What policy is asked, what it answers, and what a person decided."""

from collections.abc import Mapping
from decimal import Decimal
from typing import Annotated, Self

from pydantic import Field, model_validator

from studio.domain.base import DomainModel, ScriptVersion, Text, UsdAmount, UtcTime
from studio.domain.enums import ApprovalDecision
from studio.domain.script import FilmScript, SceneId


class VideoModelConfig(DomainModel):
    """The video model a run renders with. It is part of every scene's idempotency key."""

    profile: Text
    provider: Text
    model: Text
    resolution: Text
    cost_per_second_usd: UsdAmount
    clip_seconds: tuple[Annotated[int, Field(ge=1)], ...] = ()
    """The only lengths this model makes. Empty when it makes any."""
    keeps_idempotency_key: bool = False
    """Whether the provider bills an order once that comes twice under one key. It changes no key."""

    def paid_seconds(self, wanted: int) -> int:
        """The shortest clip that is long enough, or else the longest there is. That one is made, and paid."""
        long_enough = [seconds for seconds in self.clip_seconds if seconds >= wanted]
        return min(long_enough, default=max(self.clip_seconds, default=wanted))

    def price_usd(self, wanted: int) -> Decimal:
        return self.paid_seconds(wanted) * self.cost_per_second_usd


class PolicyInput(DomainModel):
    run_id: Text
    script: FilmScript
    video_model: VideoModelConfig
    auto_approve_script: bool
    scene_models: Mapping[SceneId, VideoModelConfig] = Field(default_factory=dict)
    """The scenes that are rendered with another model, because a person took over."""
    spent_usd: UsdAmount = Decimal(0)
    """What clips that a person gave up may have cost."""

    @property
    def estimated_render_cost_usd(self) -> Decimal:
        models = [(scene, self.scene_models.get(scene.id, self.video_model)) for scene in self.script.scenes]
        return sum((model.price_usd(scene.duration_seconds) for scene, model in models), self.spent_usd)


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
