from datetime import timedelta
from itertools import product

import pytest
from pydantic import ValidationError

from studio.domain import ALLOWED_TRANSITIONS, InvalidTransition, OutcomePath, RunStatus, transition
from tests.builders import NOW, make_run

FINAL = {RunStatus.COMPLETED, RunStatus.STOPPED_WITHOUT_RENDER, RunStatus.CANCELLED, RunStatus.FAILED}


@pytest.mark.parametrize(("current", "to"), list(product(RunStatus, RunStatus)))
def test_only_the_listed_steps_are_taken(current: RunStatus, to: RunStatus) -> None:
    run = make_run(status=current, stop_reason="made for the test")
    if to in ALLOWED_TRANSITIONS[current]:
        assert transition(run, to, stop_reason="tried it").status is to
    else:
        with pytest.raises(InvalidTransition):
            transition(run, to)


def test_the_final_states_are_the_ones_without_a_next_step() -> None:
    assert {status for status, steps in ALLOWED_TRANSITIONS.items() if not steps} == FINAL
    assert set(ALLOWED_TRANSITIONS) == set(RunStatus)


@pytest.mark.parametrize(
    ("status", "from_"),
    [
        (RunStatus.RENDERING, {RunStatus.DRAFTING, RunStatus.AWAITING_APPROVAL, RunStatus.HUMAN_TAKEOVER}),
        (RunStatus.STOPPED_WITHOUT_RENDER, {RunStatus.DRAFTING, RunStatus.AWAITING_APPROVAL}),
        (RunStatus.HUMAN_TAKEOVER, {RunStatus.RENDERING}),
        (RunStatus.ASSEMBLING, {RunStatus.RENDERING}),
        (RunStatus.COMPLETED, {RunStatus.ASSEMBLING}),
        (RunStatus.CANCELLED, set(RunStatus) - FINAL),
        (RunStatus.FAILED, set(RunStatus) - FINAL),
    ],
)
def test_a_status_has_only_these_ways_in(status: RunStatus, from_: set[RunStatus]) -> None:
    """Money is spent in `rendering`, so nothing may lead there without a decision about the script."""
    assert {current for current, steps in ALLOWED_TRANSITIONS.items() if status in steps} == from_


def test_every_status_can_be_reached() -> None:
    reached = {RunStatus.CREATED}.union(*ALLOWED_TRANSITIONS.values())
    assert reached == set(RunStatus)


def test_a_step_brings_its_changes_with_it() -> None:
    run = make_run(status=RunStatus.DRAFTING)
    stopped = transition(
        run,
        RunStatus.STOPPED_WITHOUT_RENDER,
        outcome=OutcomePath.STOP_WITHOUT_RENDER,
        stop_reason="over budget",
        updated_at=NOW + timedelta(minutes=1),
    )
    assert (stopped.outcome, stopped.stop_reason) == (OutcomePath.STOP_WITHOUT_RENDER, "over budget")
    assert run.status is RunStatus.DRAFTING


@pytest.mark.parametrize("to", [RunStatus.STOPPED_WITHOUT_RENDER, RunStatus.FAILED])
def test_a_run_that_stops_says_why(to: RunStatus) -> None:
    with pytest.raises(ValidationError, match=f"a run that is {to} needs a stop_reason"):
        transition(make_run(status=RunStatus.DRAFTING), to)


def test_a_steps_changes_are_checked() -> None:
    with pytest.raises(ValidationError):
        transition(make_run(), RunStatus.DRAFTING, script_version=0)


def test_a_refused_step_says_which() -> None:
    with pytest.raises(InvalidTransition, match="can't go from completed to rendering"):
        transition(make_run(status=RunStatus.COMPLETED), RunStatus.RENDERING)
