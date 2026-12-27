from decimal import Decimal

import pytest

from studio.domain import FilmScript, PolicyDecision, PolicyInput
from studio.policy import PolicyRules, YamlPolicyEngine
from tests.builders import make_character, make_evidence, make_policy_input, make_scene, make_script, make_video_model

RULES = PolicyRules(
    version="test",
    max_scenes=2,
    max_render_cost_usd=Decimal(10),
    auto_approve_budget_usd=Decimal(4),
    disallowed_terms=("gore", "graphic violence"),
)


def ask(policy_input: PolicyInput) -> PolicyDecision:
    return YamlPolicyEngine(RULES).evaluate(policy_input)


def costing(usd: str, *, auto_approve: bool = False) -> PolicyInput:
    """A film of one ten-second scene that costs this much."""
    return make_policy_input(
        script=make_script(scenes=(make_scene(duration_seconds=10),)),
        video_model=make_video_model(cost_per_second_usd=Decimal(usd) / 10),
        auto_approve_script=auto_approve,
    )


def broken_rules(decision: PolicyDecision) -> list[str]:
    return [violation.rule for violation in decision.violations]


def test_a_decision_says_what_it_was_based_on() -> None:
    decision = ask(costing("3"))
    assert decision.allow
    assert (decision.policy_version, decision.estimated_render_cost_usd) == ("test", Decimal(3))


@pytest.mark.parametrize(("count", "allowed"), [(1, True), (2, True), (3, False)])
def test_a_film_has_so_many_scenes(count: int, *, allowed: bool) -> None:
    scenes = tuple(make_scene(id=f"s0{number}") for number in range(count))
    assert ask(make_policy_input(script=make_script(scenes=scenes))).allow is allowed


@pytest.mark.parametrize(("usd", "allowed"), [("9.99", True), ("10", True), ("10.01", False)])
def test_a_film_costs_so_much(usd: str, *, allowed: bool) -> None:
    decision = ask(costing(usd))
    assert broken_rules(decision) == ([] if allowed else ["max_render_cost"])


@pytest.mark.parametrize(("usd", "allowed"), [("4", True), ("4.01", False)])
def test_a_film_nobody_approves_costs_less(usd: str, *, allowed: bool) -> None:
    assert broken_rules(ask(costing(usd, auto_approve=True))) == ([] if allowed else ["auto_approve_budget"])
    assert ask(costing(usd)).allow


PLACES = {
    "the title": [make_script(title="Gore")],
    "the logline": [make_script(logline="Some gore.")],
    "character snail": [
        make_script(characters=(make_character(name="Gore"),)),
        make_script(characters=(make_character(description="Full of gore."),)),
    ],
    "scene s01": [
        make_script(scenes=(make_scene(title="Gore"),)),
        make_script(scenes=(make_scene(prompt="Lots of gore."),)),
        make_script(scenes=(make_scene(narration="And then, gore!"),)),
    ],
}


@pytest.mark.parametrize(("where", "script"), [(where, script) for where in PLACES for script in PLACES[where]])
def test_a_term_is_named_with_its_place(where: str, script: FilmScript) -> None:
    decision = ask(make_policy_input(script=script))
    assert [violation.message for violation in decision.violations] == [f"{where} has the term 'gore'"]


def test_every_term_is_told_for_every_place() -> None:
    scene = make_scene(narration="Gore, and graphic violence.")
    decision = ask(make_policy_input(script=make_script(title="Gore", scenes=(scene,))))
    assert [violation.message for violation in decision.violations] == [
        "the title has the term 'gore'",
        "scene s01 has the term 'gore'",
        "scene s01 has the term 'graphic violence'",
    ]


def test_two_texts_side_by_side_make_no_term() -> None:
    scene = make_scene(prompt="The snail looks graphic", narration="Violence is not its thing.")
    assert ask(make_policy_input(script=make_script(scenes=(scene,)))).allow


def test_evidence_may_speak_of_anything() -> None:
    script = make_script(evidence=(make_evidence(quote="A history of gore."),))
    assert ask(make_policy_input(script=script)).allow


def test_every_problem_is_told_at_once() -> None:
    scenes = tuple(make_scene(id=f"s0{number}", duration_seconds=10) for number in range(3))
    asked = make_policy_input(
        script=make_script(title="Graphic violence", scenes=scenes),
        video_model=make_video_model(cost_per_second_usd=Decimal(1)),
        auto_approve_script=True,
    )
    decision = ask(asked)
    assert broken_rules(decision) == ["max_scenes", "max_render_cost", "auto_approve_budget", "disallowed_term"]
    assert [violation.message for violation in decision.violations] == [
        "3 scenes; the most is 2",
        "rendering costs about $30; the most is $10",
        "rendering costs about $30; without an approval the most is $4",
        "the title has the term 'graphic violence'",
    ]
