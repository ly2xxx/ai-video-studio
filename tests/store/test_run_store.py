"""Every test runs on SQLite, and on Postgres when there is one."""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import Engine, event, text

from studio.domain import (
    ApprovalDecision,
    CompensationStatus,
    InvalidTransition,
    JobStatus,
    ModelUsage,
    RunStatus,
    evolve,
)
from studio.store import Base, make_session_factory
from studio.store.run_store import AlreadyRecorded, RecordNotFound, RunNotFound, RunStore, StaleJob, Step
from studio.store.tables import AuditEventRow
from tests.builders import (
    NOW,
    RUN_ID,
    make_decision,
    make_grant,
    make_job,
    make_result,
    make_run,
    make_script,
)

STEP = Step(actor="mara", node="api", event="something_happened")
LATER = NOW + timedelta(minutes=5)


@pytest.fixture
def store(engine: Engine) -> RunStore:
    """A store that holds one run and whose clock stands still."""
    store = RunStore(make_session_factory(engine), clock=lambda: LATER)
    store.create_run(make_run(), STEP)
    return store


def last_changes(store: RunStore) -> dict[str, tuple[object, object]]:
    return {change.field: (change.before, change.after) for change in store.list_events(RUN_ID)[-1].changes}


# Runs


def test_a_run_is_read_back_as_it_was_saved(store: RunStore) -> None:
    assert store.get_run(RUN_ID) == make_run()


def test_a_run_nobody_made_is_not_found(store: RunStore) -> None:
    with pytest.raises(RunNotFound):
        store.get_run("nobody")
    with pytest.raises(RunNotFound):
        store.record_event("nobody", STEP)


def test_runs_come_newest_first_a_page_at_a_time(store: RunStore) -> None:
    for number in (1, 2, 3):
        store.create_run(make_run(id=f"run-{number}", created_at=NOW + timedelta(seconds=number)), STEP)
    first = store.list_runs(limit=2)
    second = store.list_runs(limit=2, before=first[-1].id)
    assert [run.id for run in (*first, *second)] == ["run-3", "run-2", "run-1", RUN_ID]


def test_runs_made_at_the_same_moment_are_on_one_page_only(store: RunStore) -> None:
    store.create_run(make_run(id="a"), STEP)
    store.create_run(make_run(id="b"), STEP)
    pages = [store.list_runs(limit=1)]
    while pages[-1]:
        pages.append(store.list_runs(limit=1, before=pages[-1][0].id))
    assert [run.id for page in pages for run in page] == ["b", "a", RUN_ID]


# Steps


def test_a_step_saves_the_status_and_its_reason_together(store: RunStore) -> None:
    store.transition(RUN_ID, RunStatus.DRAFTING, STEP)
    stopped = store.transition(RUN_ID, RunStatus.STOPPED_WITHOUT_RENDER, STEP, stop_reason="too sad")
    assert store.get_run(RUN_ID) == stopped
    assert (stopped.status, stopped.updated_at) == (RunStatus.STOPPED_WITHOUT_RENDER, LATER)
    assert last_changes(store) == {
        "status": ("drafting", "stopped_without_render"),
        "stop_reason": (None, "too sad"),
    }


def test_a_step_is_judged_by_the_status_the_run_has_now(store: RunStore) -> None:
    """Two people decide on the same page. The second one is told, and nothing of theirs is kept."""
    store.transition(RUN_ID, RunStatus.CANCELLED, STEP)
    with pytest.raises(InvalidTransition):
        store.transition(RUN_ID, RunStatus.DRAFTING, STEP)
    assert store.get_run(RUN_ID).status is RunStatus.CANCELLED
    assert len(store.list_events(RUN_ID)) == 2


# Scripts and decisions


def test_a_new_script_becomes_the_current_one_and_the_old_one_stays(store: RunStore) -> None:
    first, second = make_script(), make_script(version=2, title="The Slower Road")
    store.save_script(RUN_ID, first, STEP)
    run = store.save_script(RUN_ID, second, STEP)
    assert run.script_version == 2
    assert store.get_script(RUN_ID) == second
    assert store.get_script(RUN_ID, version=1) == first
    assert last_changes(store) == {"script_version": (1, 2)}


def test_a_script_version_is_written_once(store: RunStore) -> None:
    store.save_script(RUN_ID, make_script(), STEP)
    with pytest.raises(AlreadyRecorded):
        store.save_script(RUN_ID, make_script(title="Another"), STEP)
    assert store.get_script(RUN_ID).title == make_script().title


def test_a_missing_script_is_not_found(store: RunStore) -> None:
    with pytest.raises(RecordNotFound):
        store.get_script(RUN_ID)


def test_the_latest_decisions_are_the_ones_that_count(store: RunStore) -> None:
    assert store.latest_policy(RUN_ID) is None
    assert store.latest_approval(RUN_ID) is None
    store.record_policy(RUN_ID, 1, make_decision("13 scenes"), STEP)
    store.record_policy(RUN_ID, 2, make_decision(), STEP)
    store.record_approval(make_grant(), STEP)
    store.record_approval(make_grant(script_version=2, decision=ApprovalDecision.REJECTED, reason="dull"), STEP)
    assert store.latest_policy(RUN_ID) == make_decision()
    approval = store.latest_approval(RUN_ID)
    assert approval is not None
    assert approval.reason == "dull"


def test_a_script_version_is_decided_once(store: RunStore) -> None:
    store.record_approval(make_grant(), STEP)
    with pytest.raises(AlreadyRecorded):
        store.record_approval(make_grant(decision=ApprovalDecision.REJECTED, reason="on second thought"), STEP)


# Renders


def test_jobs_are_saved_together_or_not_at_all(store: RunStore) -> None:
    store.add_jobs(RUN_ID, [make_job()], STEP)
    other = make_job(id="job-2", scene_id="s02", idempotency_key="b" * 64)
    with pytest.raises(AlreadyRecorded):
        store.add_jobs(RUN_ID, [other, make_job(id="job-3")], STEP)
    assert store.list_jobs(RUN_ID) == (make_job(),)


def test_a_changed_job_tells_what_changed(store: RunStore) -> None:
    store.add_jobs(RUN_ID, [make_job()], STEP)
    saved = store.update_job(evolve(make_job(), status=JobStatus.SUBMITTED, provider_job_id="p1"), STEP)
    assert store.get_job("job-1") == saved
    assert (saved.revision, saved.updated_at) == (2, LATER)
    assert last_changes(store) == {
        "render_jobs.s01.status": ("pending", "submitted"),
        "render_jobs.s01.provider_job_id": (None, "p1"),
    }


def test_the_slower_of_two_workers_is_refused(store: RunStore) -> None:
    store.add_jobs(RUN_ID, [make_job()], STEP)
    read_by_both = store.get_job("job-1")
    store.update_job(evolve(read_by_both, status=JobStatus.SUBMITTED), STEP)
    with pytest.raises(StaleJob):
        store.update_job(evolve(read_by_both, status=JobStatus.CANCELLED), STEP)
    assert store.get_job("job-1").status is JobStatus.SUBMITTED


def test_a_missing_job_is_not_found(store: RunStore) -> None:
    with pytest.raises(RecordNotFound, match="job nobody"):
        store.get_job("nobody")
    with pytest.raises(RecordNotFound, match="job job-1"):
        store.update_job(make_job(), STEP)


def test_a_job_has_one_result(store: RunStore) -> None:
    store.add_jobs(RUN_ID, [make_job()], STEP)
    store.add_result(make_result(), STEP)
    with pytest.raises(AlreadyRecorded):
        store.add_result(make_result(cost_usd=Decimal(9)), STEP)
    assert store.list_results(RUN_ID) == (make_result(),)


def cancel_the_assembly(store: RunStore) -> None:
    for status in (RunStatus.DRAFTING, RunStatus.RENDERING, RunStatus.ASSEMBLING, RunStatus.CANCELLED):
        store.transition(RUN_ID, status, STEP, script_version=1)


def test_a_compensation_is_ticked_off(store: RunStore) -> None:
    cancel_the_assembly(store)
    (task,) = store.list_pending_compensations()
    assert task.object_keys == (f"runs/{RUN_ID}/film/1.mp4", f"runs/{RUN_ID}/film/1.vtt")
    assert task.reason == "the run went from assembling to cancelled"
    assert f"compensation_tasks.{task.id}" in last_changes(store)
    done = evolve(task, status=CompensationStatus.DONE, completed_at=LATER)
    store.update_compensation(done, STEP)
    assert store.list_compensations(RUN_ID) == (store.get_compensation(task.id),) == (done,)
    assert store.list_pending_compensations() == ()
    assert last_changes(store)[f"compensation_tasks.{task.id}.status"] == ("pending", "done")
    with pytest.raises(RecordNotFound, match="compensation task other"):
        store.update_compensation(evolve(done, id="other"), STEP)


# Audit


def test_an_event_says_who_where_what_and_at_what_cost(store: RunStore) -> None:
    usage = ModelUsage(model="m", prompt_tokens=10, completion_tokens=5, estimated_cost_usd=Decimal("0.0001"))
    store.record_event(RUN_ID, Step(actor="agent", node="draft", event="script_drafted", usage=usage))
    first, second = store.list_events(RUN_ID)
    assert (first.sequence, second.sequence) == (1, 2)
    assert (second.actor, second.node, second.event, second.usage) == ("agent", "draft", "script_drafted", usage)
    assert (second.trace_id, second.at, second.changes) == (RUN_ID, LATER, ())


def with_renders(store: RunStore) -> None:
    store.add_jobs(RUN_ID, [make_job()], STEP)
    cancel_the_assembly(store)


FIRST_WRITES: dict[str, Callable[[RunStore], object]] = {
    "transition": lambda store: store.transition(RUN_ID, RunStatus.DRAFTING, STEP),
    "save_script": lambda store: store.save_script(RUN_ID, make_script(), STEP),
    "record_policy": lambda store: store.record_policy(RUN_ID, 1, make_decision(), STEP),
    "record_approval": lambda store: store.record_approval(make_grant(), STEP),
    "add_jobs": lambda store: store.add_jobs(RUN_ID, [make_job()], STEP),
    "record_event": lambda store: store.record_event(RUN_ID, STEP),
}
LATER_WRITES: dict[str, Callable[[RunStore], object]] = {
    "update_job": lambda store: store.update_job(evolve(make_job(), status=JobStatus.SUBMITTED), STEP),
    "add_result": lambda store: store.add_result(make_result(), STEP),
    "update_compensation": lambda store: store.update_compensation(
        evolve(store.list_pending_compensations()[0], status=CompensationStatus.DONE), STEP
    ),
}


@pytest.fixture(params=[*FIRST_WRITES, *LATER_WRITES])
def write(request: pytest.FixtureRequest, store: RunStore) -> Callable[[RunStore], object]:
    """Each method that writes, with what it needs already there."""
    if request.param in FIRST_WRITES:
        return FIRST_WRITES[request.param]
    with_renders(store)
    return LATER_WRITES[request.param]


def test_a_write_appends_one_event(store: RunStore, write: Callable[[RunStore], object]) -> None:
    before = len(store.list_events(RUN_ID))
    write(store)
    assert len(store.list_events(RUN_ID)) == before + 1


@pytest.fixture
def broken_audit() -> Iterator[None]:
    """The audit trail can't be written: the disk is full, say."""

    def fail(*_: object) -> None:
        raise OSError("disk full")

    event.listen(AuditEventRow, "before_insert", fail)
    yield
    event.remove(AuditEventRow, "before_insert", fail)


def test_a_change_without_its_event_is_undone(
    store: RunStore, engine: Engine, write: Callable[[RunStore], object], request: pytest.FixtureRequest
) -> None:
    before = snapshot(engine)
    request.getfixturevalue("broken_audit")
    with pytest.raises(OSError, match="disk full"):
        write(store)
    assert snapshot(engine) == before


def snapshot(engine: Engine) -> dict[str, list[str]]:
    with engine.connect() as connection:
        return {
            table: [str(row) for row in connection.execute(text(f"SELECT * FROM {table}"))]  # noqa: S608
            for table in Base.metadata.tables
        }


def test_writers_of_one_run_take_turns(store: RunStore) -> None:
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: store.record_event(RUN_ID, STEP), range(40)))
    assert [event.sequence for event in store.list_events(RUN_ID)] == list(range(1, 42))


def test_only_one_of_two_people_who_decide_at_once_is_heard(store: RunStore) -> None:
    def decide(to: RunStatus) -> RunStatus | None:
        try:
            return store.transition(RUN_ID, to, STEP).status
        except InvalidTransition:
            return None

    with ThreadPoolExecutor(2) as pool:
        decided = set(pool.map(decide, [RunStatus.CANCELLED, RunStatus.DRAFTING]))
    assert RunStatus.CANCELLED in decided
    assert store.get_run(RUN_ID).status is RunStatus.CANCELLED
