"""What was found for a run, and what people decided about its scripts."""

import pytest
from sqlalchemy import Engine

from studio.domain import ApproveScript, RejectScript, ReviseScript, RunStatus, ScriptReview, evolve
from studio.store import make_session_factory
from studio.store.run_store import AlreadyRecorded, RunNotFound, RunStore, StaleReview, Step
from tests.builders import RUN_ID, make_evidence, make_run, make_script

STEP = Step(actor="mara", node="api", event="something_happened")
YES = ScriptReview(command=ApproveScript(script_version=1), actor="mara")


@pytest.fixture
def store(engine: Engine) -> RunStore:
    """A store with one run, whose first script waits for a decision."""
    store = RunStore(make_session_factory(engine))
    store.create_run(make_run(), STEP)
    store.transition(RUN_ID, RunStatus.DRAFTING, STEP)
    store.save_script(RUN_ID, make_script(), STEP)
    store.transition(RUN_ID, RunStatus.AWAITING_APPROVAL, STEP)
    return store


def test_new_evidence_takes_the_place_of_the_old(store: RunStore) -> None:
    first, second = make_evidence(), evolve(make_evidence(), id="e2", quote="Snails sleep for three years.")
    store.save_evidence(RUN_ID, (first,), STEP)
    store.save_evidence(RUN_ID, (second, first), STEP)
    assert store.list_evidence(RUN_ID) == (second, first)


def test_the_audit_trail_names_the_evidence_and_leaves_out_its_words(store: RunStore) -> None:
    evidence = make_evidence()
    store.save_evidence(RUN_ID, (evidence,), STEP)
    event = store.list_events(RUN_ID)[-1].model_dump_json()
    assert evidence.source_name in event
    assert evidence.quote not in event


def test_a_decision_is_kept_with_its_event(store: RunStore) -> None:
    assert store.get_review(RUN_ID, 1) is None
    before = len(store.list_events(RUN_ID))
    store.save_review(RUN_ID, YES, STEP)
    assert store.get_review(RUN_ID, 1) == YES
    assert len(store.list_events(RUN_ID)) == before + 1


def test_each_version_is_decided_once(store: RunStore) -> None:
    store.save_review(RUN_ID, YES, STEP)
    before = store.list_events(RUN_ID)
    no = ScriptReview(command=RejectScript(script_version=1, reason="too slow"), actor="tomas")
    with pytest.raises(AlreadyRecorded):
        store.save_review(RUN_ID, no, STEP)
    assert store.get_review(RUN_ID, 1) == YES
    assert store.list_events(RUN_ID) == before


def test_a_decision_about_a_script_that_does_not_wait_is_refused(store: RunStore) -> None:
    with pytest.raises(StaleReview, match=f"script 2 of run {RUN_ID} isn't waiting for a decision"):
        store.save_review(RUN_ID, ScriptReview(command=ApproveScript(script_version=2), actor="mara"), STEP)
    store.transition(RUN_ID, RunStatus.DRAFTING, STEP)
    again = ScriptReview(command=ReviseScript(script_version=1, feedback="more rain"), actor="mara")
    with pytest.raises(StaleReview):
        store.save_review(RUN_ID, again, STEP)
    assert store.get_review(RUN_ID, 1) is None


def test_a_run_nobody_made_has_no_place_for_a_decision(store: RunStore) -> None:
    with pytest.raises(RunNotFound):
        store.save_review("nobody", YES, STEP)
