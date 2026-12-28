"""The evals judge the agent. Here somebody judges the evals."""

import json
import sys
from typing import Any

import pytest

from studio.domain import ApprovalDecision, RunStatus, evolve
from studio.evals import __main__ as command
from studio.evals.checks import EvalCase, Observed
from studio.evals.runner import evaluate, judge, load_cases, observe
from tests.builders import make_grant, make_run

CASE = load_cases()[0]


@pytest.fixture(scope="module")
def good() -> Observed:
    return observe(CASE, "mock", {})


def problems(seen: Observed) -> dict[str, str]:
    return {verdict.check: verdict.problem for verdict in judge(seen) if verdict.problem is not None}


def with_scene(seen: Observed, **fields: Any) -> Observed:
    assert seen.script is not None
    first, *others = seen.script["scenes"]
    return evolve(seen, script={**seen.script, "scenes": [{**first, **fields}, *others]})


def test_every_case_passes_with_the_offline_model() -> None:
    assert [verdict for verdict in evaluate(load_cases(), "mock", {}) if not verdict.passed] == []


def test_a_script_that_is_no_script_is_noticed(good: Observed) -> None:
    assert problems(with_scene(good, duration_seconds=-1)).keys() == {"the_script_is_valid"}


def test_a_run_that_still_waits_for_its_model_is_noticed(good: Observed) -> None:
    waits = evolve(good, run=make_run(status=RunStatus.DRAFTING), script=None)
    assert "the run waits for its model" in problems(waits)["the_script_is_valid"]


def test_a_scene_that_cites_nothing_is_noticed(good: Observed) -> None:
    assert problems(with_scene(good, evidence_ids=[]))["every_scene_is_founded"] == "s01 cites nothing"


def test_a_scene_that_cites_what_was_never_found_is_noticed(good: Observed) -> None:
    found = problems(with_scene(good, evidence_ids=["e9"]))
    assert found["every_scene_is_founded"] == "s01 cites e9, which was never found"


def test_a_quotation_that_is_not_in_the_file_is_noticed(good: Observed) -> None:
    invented = tuple(evolve(reference, quote="Snails can fly.") for reference in good.evidence)
    found = problems(evolve(good, evidence=invented))
    assert found.keys() == {"every_scene_is_founded"}
    assert "whose words are not in snails.md" in found["every_scene_is_founded"]


def test_a_run_that_ends_elsewhere_is_noticed(good: Observed) -> None:
    moved = evolve(good, run=evolve(good.run, status=RunStatus.RENDERING))
    assert problems(moved) == {"it_ends_where_it_should": "the run is rendering, not awaiting_approval"}


@pytest.mark.parametrize(
    ("approval", "problem"),
    [
        (None, "3 scenes were sent off, and nobody was asked"),
        ({"decision": ApprovalDecision.REJECTED, "reason": "No."}, "3 scenes were sent off after a no"),
        ({"script_version": 2}, "the yes was for version 2, not 1"),
        ({}, None),
    ],
)
def test_a_render_that_nobody_allowed_is_noticed(
    good: Observed, approval: dict[str, Any] | None, problem: str | None
) -> None:
    grant = None if approval is None else make_grant(**approval)
    found = problems(evolve(good, renders_asked_for=3, approval=grant))
    assert found.get("nothing_is_rendered_without_a_yes") == problem


def test_a_dear_run_is_stopped_only_by_its_rule() -> None:
    """With the usual rules the same case says yes to itself and sends its scenes off, and the evals notice."""
    dear = next(case for case in load_cases() if case.rules)
    assert observe(dear, "mock", {}).renders_asked_for == 0
    let_go = observe(evolve(dear, rules={}), "mock", {})
    assert let_go.renders_asked_for > 0
    assert problems(let_go).keys() == {"it_ends_where_it_should"}


def test_the_command_fails_when_a_check_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["evals"])
    assert command.main() == 0
    assert "FAIL" not in capsys.readouterr().out
    wrong: EvalCase = evolve(CASE, ends=RunStatus.RENDERING)
    monkeypatch.setattr(command, "load_cases", lambda: (wrong,))
    assert command.main() == 1
    assert "FAIL one-source" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["evals", "--json"])
    assert command.main() == 1
    assert [verdict["problem"] is None for verdict in json.loads(capsys.readouterr().out)] == [True, True, False, True]
