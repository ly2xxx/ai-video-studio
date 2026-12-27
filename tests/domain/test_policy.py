from decimal import Decimal

import pytest
from pydantic import ValidationError

from studio.domain import ApprovalDecision, ApprovalGrant, PolicyDecision, PolicyViolation
from tests.builders import NOW, RUN_ID, make_policy_input, make_scene, make_script, make_video_model

TOO_LONG = PolicyViolation(rule="max_scenes", message="13 scenes; the most is 12")


def decide(*violations: PolicyViolation, allow: bool) -> PolicyDecision:
    return PolicyDecision(
        allow=allow, violations=violations, policy_version="1", estimated_render_cost_usd=Decimal("0.80")
    )


def grant(decision: ApprovalDecision, reason: str | None) -> ApprovalGrant:
    return ApprovalGrant(
        run_id=RUN_ID, script_version=1, decision=decision, actor="mara", reason=reason, decided_at=NOW
    )


def test_a_decision_allows_only_without_violations() -> None:
    assert decide(allow=True).allow
    assert not decide(TOO_LONG, allow=False).allow


def test_a_decision_that_contradicts_itself_is_refused() -> None:
    with pytest.raises(ValidationError, match="exactly when"):
        decide(TOO_LONG, allow=True)
    with pytest.raises(ValidationError, match="exactly when"):
        decide(allow=False)


def test_a_rejection_says_why() -> None:
    assert grant(ApprovalDecision.REJECTED, "too sad").reason == "too sad"


@pytest.mark.parametrize("reason", [None, "", "  "])
def test_a_rejection_without_a_reason_is_refused(reason: str | None) -> None:
    with pytest.raises(ValidationError):
        grant(ApprovalDecision.REJECTED, reason)


@pytest.mark.parametrize("decision", [ApprovalDecision.APPROVED, ApprovalDecision.AUTO_APPROVED])
def test_an_approval_needs_no_reason(decision: ApprovalDecision) -> None:
    assert grant(decision, None).reason is None


def test_the_estimate_is_every_second_at_the_models_price() -> None:
    script = make_script(scenes=(make_scene(duration_seconds=8), make_scene(id="s02", duration_seconds=3)))
    video_model = make_video_model(cost_per_second_usd=Decimal("0.10"))
    assert make_policy_input(script=script, video_model=video_model).estimated_render_cost_usd == Decimal("1.10")


@pytest.mark.parametrize(
    ("lengths", "wanted", "paid"), [((), 7, 7), ((4, 6, 8), 7, 8), ((8, 4, 6), 4, 4), ((4, 6, 8), 12, 8)]
)
def test_a_scene_costs_the_clip_that_the_model_can_make(lengths: tuple[int, ...], wanted: int, paid: int) -> None:
    video_model = make_video_model(cost_per_second_usd=Decimal("0.10"), clip_seconds=lengths)
    assert video_model.paid_seconds(wanted) == paid
    script = make_script(scenes=(make_scene(duration_seconds=wanted),))
    asked = make_policy_input(script=script, video_model=video_model)
    assert asked.estimated_render_cost_usd == paid * Decimal("0.10")


def test_a_scene_with_another_model_has_its_own_price() -> None:
    """Two scenes of 4 seconds for $0.20 and $2, and $1 that is spent already."""
    asked = make_policy_input(
        script=make_script(scenes=(make_scene(duration_seconds=4), make_scene(id="s02", duration_seconds=4))),
        video_model=make_video_model(cost_per_second_usd="0.05"),
        scene_models={"s02": make_video_model(cost_per_second_usd="0.50")},
        spent_usd="1",
    )
    assert asked.estimated_render_cost_usd == Decimal("3.20")


def test_a_price_below_zero_is_refused() -> None:
    with pytest.raises(ValidationError):
        make_video_model(cost_per_second_usd=Decimal("-0.01"))
