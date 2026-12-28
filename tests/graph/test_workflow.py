"""The ways a run can go before anything is rendered. On SQLite, and on Postgres when there is one."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import Engine

from studio.domain import (
    ApprovalDecision,
    EditScript,
    ModelUsage,
    OutcomePath,
    RejectScript,
    ReviseScript,
    RunStatus,
    evolve,
    utc_now,
)
from studio.gateways.catalog import UnknownProfile
from studio.gateways.errors import ModelRefused, ModelUnavailable, ScriptRejected
from studio.gateways.factory import MissingKey
from studio.graph.runner import MODEL_PATIENCE, WorkflowRunner
from studio.graph.service import SourceFile
from studio.policy import load_rules
from studio.store.run_store import AlreadyRecorded, StaleReview, Step
from studio.worker.recovery import recover_stalled_work
from tests.graph.studio import SNAILS, Studio, approve, assert_rendering


def test_a_run_waits_for_a_person(studio: Studio) -> None:
    run = studio.start()
    assert (run.status, run.script_version) == (RunStatus.AWAITING_APPROVAL, 1)
    assert studio.store.list_evidence(run.id)[0].source_name == "snails.md"
    assert studio.store.latest_approval(run.id) is None
    assert studio.queue.renders == []


def test_an_approved_script_is_rendered(studio: Studio) -> None:
    run = studio.review(studio.start(), approve())
    assert_rendering(studio, run, version=1)
    grant = studio.store.latest_approval(run.id)
    assert grant is not None
    assert (grant.decision, grant.actor) == (ApprovalDecision.APPROVED, "mara")


def test_a_rejected_script_costs_nothing(studio: Studio) -> None:
    run = studio.review(studio.start(), RejectScript(script_version=1, reason="too slow"))
    assert (run.status, run.outcome) == (RunStatus.STOPPED_WITHOUT_RENDER, OutcomePath.STOP_WITHOUT_RENDER)
    assert run.stop_reason == "too slow"
    assert studio.store.list_jobs(run.id) == ()
    assert studio.queue.renders == []


def test_a_script_is_revised_until_it_is_right(studio: Studio) -> None:
    run = studio.start()
    for version, feedback in ((1, "more rain"), (2, "less rain in scene 2")):
        run = studio.review(run, ReviseScript(script_version=version, feedback=feedback))
        assert (run.status, run.script_version) == (RunStatus.AWAITING_APPROVAL, version + 1)
        request = studio.writer.requests[-1]
        assert request.feedback == feedback
        assert request.previous == studio.store.get_script(run.id, version)
    assert_rendering(studio, studio.review(run, approve(3)), version=3)
    assert len(studio.writer.requests) == 3


def test_an_edited_scene_is_a_new_version_and_asks_no_model(studio: Studio) -> None:
    run = studio.start()
    first = studio.store.get_script(run.id)
    scene = evolve(first.scenes[1], narration="In my own words.")
    run = studio.review(run, EditScript(script_version=1, scenes=(scene,)))
    assert (run.status, run.script_version) == (RunStatus.AWAITING_APPROVAL, 2)
    assert studio.store.get_script(run.id).scenes == (first.scenes[0], scene, first.scenes[2])
    assert len(studio.writer.requests) == 1
    assert_rendering(studio, studio.review(run, approve(2)), version=2)


def test_an_edit_is_asked_about_too(studio: Studio) -> None:
    run = studio.start()
    scene = evolve(studio.store.get_script(run.id).scenes[0], prompt="A lot of gore.")
    run = studio.review(run, EditScript(script_version=1, scenes=(scene,)))
    assert run.status is RunStatus.STOPPED_WITHOUT_RENDER
    assert run.stop_reason == "scene s01 has the term 'gore'"
    assert studio.queue.renders == []


def test_an_edit_that_does_not_fit_is_refused_at_once(studio: Studio) -> None:
    run = studio.start()
    scene = evolve(studio.store.get_script(run.id).scenes[0], evidence_ids=("e99",))
    with pytest.raises(ValueError, match="unknown evidence: e99"):
        studio.review(run, EditScript(script_version=1, scenes=(scene,)))
    assert_rendering(studio, studio.review(run, approve()), version=1)


def test_a_run_that_needs_no_approval_goes_straight_on(studio: Studio) -> None:
    run = studio.start(auto_approve_script=True)
    assert_rendering(studio, run, version=1)
    grant = studio.store.latest_approval(run.id)
    assert grant is not None
    assert grant.decision is ApprovalDecision.AUTO_APPROVED


def test_a_dear_run_without_an_approval_is_stopped(engine: Engine) -> None:
    studio = Studio(engine, rules=evolve(load_rules(), auto_approve_budget_usd="0.10"))
    run = studio.start(auto_approve_script=True)
    assert (run.status, run.outcome) == (RunStatus.STOPPED_WITHOUT_RENDER, OutcomePath.STOP_WITHOUT_RENDER)
    assert run.stop_reason == "rendering costs about $0.60; without an approval the most is $0.10"
    assert studio.store.list_jobs(run.id) == ()
    assert studio.queue.renders == []


# Things that go wrong


def test_a_file_nobody_can_read_ends_the_run_with_its_name(studio: Studio) -> None:
    run = studio.start(SourceFile(name="photo.png", data=b"\x89PNG"))
    assert run.status is RunStatus.FAILED
    assert run.stop_reason == "photo.png: only .txt, .md and .pdf files can be read"
    assert studio.writer.requests == []


def test_a_run_without_files_has_nothing_to_write_about(studio: Studio) -> None:
    run = studio.create()
    studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).stop_reason == "there is nothing in the files to write about"


def test_a_writer_that_fails_ends_the_run_and_what_it_cost_is_kept(studio: Studio) -> None:
    usage = ModelUsage(model="m", prompt_tokens=9, completion_tokens=1, estimated_cost_usd="0.01")
    studio.writer.error = ModelRefused("direct answered 401", usage)
    run = studio.start()
    assert (run.status, run.stop_reason) == (RunStatus.FAILED, "direct answered 401")
    last = studio.store.list_events(run.id)[-1]
    assert (last.node, last.usage) == ("draft_or_revise_script", usage)
    studio.runner.advance(run.id)
    assert studio.events(run)[-1] == "run_failed"


OUT = ModelUnavailable("the model can't be reached")


class Clock:
    """The runner's own. What is written down has the real time, which is `start` as good as exactly."""

    def __init__(self, studio: Studio) -> None:
        self.now = self.start = utc_now()
        self.restart(studio)

    def restart(self, studio: Studio) -> None:
        studio.runner = WorkflowRunner(studio.store, studio.lock, studio.graph, lambda: self.now)


def test_model_unavailable_records_event_and_keeps_run_status(studio: Studio, caplog: pytest.LogCaptureFixture) -> None:
    usage = ModelUsage(model="m", prompt_tokens=9, completion_tokens=1, estimated_cost_usd="0.01")
    studio.writer.error = ModelUnavailable("direct answered 503", usage)
    run = studio.start()
    assert (run.status, run.stop_reason) == (RunStatus.DRAFTING, None)
    last = studio.store.list_events(run.id)[-1]
    assert (last.event, last.node, last.usage) == ("model_unavailable", "draft_or_revise_script", usage)
    assert "waits for a model: direct answered 503" in caplog.text


def test_recovery_queues_a_run_with_model_unavailable(studio: Studio) -> None:
    studio.writer.error = OUT
    run = studio.start()
    studio.queue.runs.clear()
    assert recover_stalled_work(studio.store, studio.queue) == 1
    assert studio.queue.runs == [run.id]
    studio.writer.error = None
    studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).status is RunStatus.AWAITING_APPROVAL


def test_model_unavailable_after_revise_script_keeps_waiting_within_patience(studio: Studio) -> None:
    run, clock = studio.start(), Clock(studio)
    studio.writer.error = OUT
    waits = studio.review(run, ReviseScript(script_version=1, feedback="Shorter."))
    clock.now += MODEL_PATIENCE - timedelta(minutes=1)
    studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).status is waits.status
    assert studio.events(run)[-2:] == ["model_unavailable"] * 2
    assert recover_stalled_work(studio.store, studio.queue) == 1
    studio.writer.error = None
    studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).script_version == 2


def fails_after_patience(studio: Studio) -> None:
    clock = Clock(studio)
    run = studio.start()
    clock.now += MODEL_PATIENCE - timedelta(minutes=1)
    studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).status is RunStatus.DRAFTING
    clock.now += timedelta(minutes=2)
    studio.runner.advance(run.id)
    ended = studio.store.get_run(run.id)
    assert (ended.status, ended.stop_reason) == (RunStatus.FAILED, str(OUT))
    assert studio.events(run)[-3:] == ["model_unavailable", "model_unavailable", "run_failed"]


def test_model_unavailable_fails_after_thirty_minutes_at_a_writer(studio: Studio) -> None:
    studio.writer.error = OUT
    fails_after_patience(studio)


def test_model_unavailable_fails_after_thirty_minutes_at_ingest(
    studio: Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    def ingest(*_: object) -> None:
        raise OUT

    monkeypatch.setattr(studio.index, "ingest", ingest)
    fails_after_patience(studio)


def test_a_different_event_restarts_model_patience(studio: Studio) -> None:
    studio.writer.error = OUT
    clock = Clock(studio)
    run = studio.start()
    studio.store.record_event(run.id, Step(actor="test", node="test", event="progress"))
    clock.now += 2 * MODEL_PATIENCE
    studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).status is RunStatus.DRAFTING
    assert studio.events(run)[-2:] == ["progress", "model_unavailable"]


def test_restart_reads_patience_from_stored_events(studio: Studio) -> None:
    studio.writer.error = OUT
    clock = Clock(studio)
    run = studio.start()
    studio.restart()
    clock.restart(studio)
    clock.now += MODEL_PATIENCE + timedelta(minutes=1)
    studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).status is RunStatus.FAILED


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (
            MissingKey("direct", "OPENAI_API_KEY"),
            "model profile 'direct' needs the environment variable OPENAI_API_KEY",
        ),
        (UnknownProfile("gone"), "there is no model profile 'gone'"),
    ],
)
def test_a_model_that_is_not_set_up_ends_the_run_and_says_what_is_missing(
    studio: Studio, error: Exception, reason: str
) -> None:
    studio.writer.error = error
    run = studio.start()
    assert run.status is RunStatus.FAILED
    assert run.stop_reason is not None
    assert reason in run.stop_reason


def test_a_reason_the_database_can_not_keep_is_kept_as_well_as_it_goes(studio: Studio) -> None:
    """A model can write any key into its JSON, and the refusal repeats it."""
    studio.writer.error = ScriptRejected("- a\0b\ud800: Extra inputs are not permitted")
    run = studio.start()
    assert (run.status, run.stop_reason) == (RunStatus.FAILED, "- a\ufffdb?: Extra inputs are not permitted")


def test_a_fault_of_the_studio_leaves_the_run_where_it_is(studio: Studio) -> None:
    """The next try goes on from there."""
    studio.writer.error = OSError("the network is down")
    run = studio.create(SNAILS)
    with pytest.raises(OSError, match="the network is down"):
        studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).status is RunStatus.DRAFTING
    studio.writer.error = None
    studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).status is RunStatus.AWAITING_APPROVAL


# Decisions


def test_a_version_is_decided_once(studio: Studio) -> None:
    run = studio.start()
    studio.service.review(run.id, approve(), "mara")
    with pytest.raises(AlreadyRecorded):
        studio.service.review(run.id, RejectScript(script_version=1, reason="no"), "mara")
    studio.runner.advance(run.id)
    assert_rendering(studio, studio.store.get_run(run.id), version=1)


def test_a_decision_about_another_version_is_refused(studio: Studio) -> None:
    run = studio.review(studio.start(), ReviseScript(script_version=1, feedback="shorter"))
    with pytest.raises(StaleReview):
        studio.service.review(run.id, approve(3), "mara")
    with pytest.raises(AlreadyRecorded):
        studio.service.review(run.id, approve(1), "mara")


# Going on


def test_a_call_with_nothing_to_do_changes_nothing(studio: Studio) -> None:
    run = studio.start()
    before = studio.store.list_events(run.id)
    studio.runner.advance(run.id)
    assert studio.store.list_events(run.id) == before
    run = studio.review(run, approve())
    before = studio.store.list_events(run.id)
    studio.runner.advance(run.id)
    assert studio.store.list_events(run.id) == before
    assert len(studio.queue.renders) == 3


def test_a_decision_outlives_the_process_that_took_it(studio: Studio) -> None:
    run = studio.start()
    studio.service.review(run.id, approve(), "mara")
    studio.restart()  # and the queue lost its message
    studio.runner.advance(run.id)
    assert_rendering(studio, studio.store.get_run(run.id), version=1)


def test_two_workers_with_the_same_message_write_one_script(studio: Studio) -> None:
    run = studio.create(SNAILS)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(studio.runner.advance, [run.id] * 4))
    assert studio.store.get_run(run.id).status is RunStatus.AWAITING_APPROVAL
    assert len(studio.writer.requests) == 1
