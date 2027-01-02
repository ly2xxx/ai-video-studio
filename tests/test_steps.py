"""How the steps of a run are put together from what is saved of it."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

import pytest

from studio.domain import AuditEvent, DomainModel, StateChange
from studio.settings import Settings
from studio.steps import ObjectChange, RunStep, StoreNames, build_run_steps, store_names
from studio.store.changes import state_changes
from studio.store.tables import EvidenceRow, RenderJobRow, RunRow, ScriptRow
from tests.builders import (
    NOW,
    RUN_ID,
    make_compensation,
    make_decision,
    make_evidence,
    make_grant,
    make_job,
    make_run,
    make_script,
)

SQLITE = Settings(database_url="sqlite://")


def at(seconds: float) -> datetime:
    return NOW + timedelta(seconds=seconds)


class Trail:
    """Audit events, one second apart unless the test says when."""

    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    def add(self, node: str, event: str, *changes: StateChange, actor: str = "agent", second: float = -1) -> None:
        number = len(self.events) + 1
        when = at(second if second >= 0 else number)
        self.events.append(
            AuditEvent(
                id=f"e{number}",
                run_id=RUN_ID,
                sequence=number,
                at=when,
                actor=actor,
                node=node,
                event=event,
                changes=changes,
            )
        )


def created() -> Trail:
    trail = Trail()
    trail.add("api", "run_created", *state_changes(None, make_run()), actor="mara")
    return trail


def whole(field: str, model: DomainModel) -> StateChange:
    return StateChange(field=field, before=None, after=model.model_dump(mode="json"))


def steps_of(trail: Trail, **more: Any) -> tuple[RunStep, ...]:
    given: dict[str, Any] = {"scripts": (), "spans": (), "bookmarks": (), "settings": SQLITE}
    told = build_run_steps(RUN_ID, events=trail.events, vector_table_name="data_evidence_test", **given | more)
    assert told.run_id == RUN_ID
    assert [step.number for step in told.steps] == list(range(1, len(told.steps) + 1))
    return told.steps


def names(objects: Sequence[ObjectChange]) -> list[tuple[str, str | None]]:
    return [(change.model, change.key) for change in objects]


# Steps


def test_groups_events_and_actors() -> None:
    trail = Trail()
    trail.add("ingest_sources", "a")
    trail.add("ingest_sources", "b", actor="worker")
    trail.add("draft_or_revise_script", "c")
    trail.add("api", "review_approve", actor="operator")
    trail.add("approval_gate", "script_approved", actor="operator")
    steps = steps_of(trail)
    assert [step.node for step in steps] == ["ingest_sources", "draft_or_revise_script", "approval_gate"]
    assert [step.events for step in steps] == [("a", "b"), ("c",), ("review_approve", "script_approved")]
    assert [step.actor for step in steps] == ["agent", "agent", "operator"]
    assert [(step.began_at, step.ended_at) for step in steps] == [(at(1), at(2)), (at(3), at(3)), (at(4), at(5))]


def test_groups_events_of_the_api_that_decide_nothing_by_themselves() -> None:
    trail = created()
    trail.add("render_scene", "human_takeover", actor="worker")
    trail.add("api", "scene_resumed", actor="mara")
    trail.add("render_scene", "render_ordered", actor="worker")
    trail.add("api", "run_cancelled", actor="mara")
    assert [step.node for step in steps_of(trail)] == ["api", "render_scene", "api", "render_scene", "api"]


# Objects


def test_objects_fold_changes_and_omit_unchanged() -> None:
    evidence = make_evidence()
    found = evidence.model_dump(mode="json", exclude={"quote"})
    trail = created()
    trail.add("ingest_sources", "drafting_started", StateChange(field="status", before="created", after="drafting"))
    trail.add("ingest_sources", "evidence_found", StateChange(field="evidence", before=None, after=[found]))
    trail.add("evaluate_policy", "nothing", StateChange(field="status", before="drafting", after="drafting"))
    first, second, third = steps_of(trail)

    run = first.objects[0]
    assert (run.model, run.key, run.table, run.is_new, run.before) == (
        "FilmRun",
        None,
        RunRow.__tablename__,
        True,
        None,
    )
    assert run.after["brief"] == make_run().brief
    assert run.after["film_key"] is None  # nobody has told it, and it is a field all the same

    changed, passage = second.objects
    assert (changed.model, changed.key, changed.table, changed.is_new) == ("FilmRun", None, RunRow.__tablename__, False)
    assert changed.before is not None
    assert (changed.before["status"], changed.after["status"]) == ("created", "drafting")
    assert changed.before["brief"] == changed.after["brief"] == make_run().brief
    assert not {"updated_at", "revision"} & changed.after.keys()
    assert (passage.model, passage.key, passage.table) == ("EvidenceRef", evidence.id, EvidenceRow.__tablename__)
    assert (passage.is_new, passage.before) == (True, None)
    assert passage.after == found

    assert third.objects == ()


def test_new_script_version_uses_previous_script() -> None:
    trail = created()
    trail.add("draft_or_revise_script", "script_written", StateChange(field="script_version", before=None, after=1))
    trail.add("approval_gate", "script_edited", StateChange(field="script_version", before=1, after=2))
    steps = steps_of(trail, scripts=[make_script(version=1), make_script(version=2, title="Another road")])
    assert names(steps[1].objects) == [("FilmRun", None), ("FilmScript", "1")]
    assert steps[1].objects[1].before is None
    script = steps[2].objects[1]
    assert (script.key, script.table, script.is_new) == ("2", ScriptRow.__tablename__, True)
    assert script.before is not None
    assert (script.before["version"], script.after["version"]) == (1, 2)
    assert script.after == make_script(version=2, title="Another road").model_dump(mode="json")


def test_objects_fold_by_the_version_or_scene_that_they_are_about() -> None:
    job = make_job()
    review = {"command": {"action": "approve", "script_version": 1}, "actor": "mara"}
    trail = created()
    trail.add("draft_or_revise_script", "script_written", StateChange(field="script_version", before=None, after=1))
    trail.add("evaluate_policy", "policy_evaluated", whole("policy_decision", make_decision()))
    trail.add("api", "review_approve", StateChange(field="review", before=None, after=review), actor="mara")
    trail.add("approval_gate", "script_approved", whole("approval", make_grant()), actor="mara")
    trail.add("dispatch_scene_renders", "renders_planned", whole("render_jobs.s01", job))
    trail.add(
        "render_scene", "render_submitted", StateChange(field="render_jobs.s01.status", before="pending", after="x")
    )
    trail.add("api", "scene_resumed", whole("render_jobs.s01", make_job(id="job-2")), actor="mara")
    trail.add("api", "run_cancelled", whole("compensation_tasks.task-1", make_compensation()), actor="mara")
    steps = steps_of(trail, scripts=[make_script()])
    assert names(steps[2].objects) == [("PolicyDecision", "1")]
    assert names(steps[3].objects) == [("ScriptReview", "1"), ("ApprovalGrant", "1")]
    planned, submitted, resumed = (step.objects[0] for step in steps[4:])
    assert (planned.key, planned.table, planned.is_new) == ("s01", RenderJobRow.__tablename__, True)
    assert not {"revision", "updated_at"} & planned.after.keys()
    assert (submitted.is_new, submitted.before) == (False, planned.after)
    assert submitted.after == planned.after | {"status": "x"}
    assert (resumed.is_new, resumed.before, resumed.after["id"]) == (True, None, "job-2")
    assert names(steps[6].objects) == [("RenderJob", "s01"), ("CompensationTask", "task-1")]


# Where it is


@pytest.mark.parametrize(
    ("settings", "names"),
    [
        (SQLITE, ("SQLite", "memory", "memory", "memory", "memory", "SQLite")),
        (
            Settings(database_url="sqlite://", otlp_endpoint="http://collector:4318/v1/traces"),
            ("SQLite", "memory", "memory", "memory", "memory", "SQLite and Jaeger"),
        ),
        (
            Settings(database_url="postgresql+psycopg://db/studio"),
            ("Postgres", "Postgres, pgvector", "Postgres, LangGraph", "memory", "memory", "Postgres"),
        ),
        (
            Settings(
                database_url="postgresql+psycopg://db/studio",
                s3_bucket="films",
                redis_url="redis://queue",
                otlp_endpoint="http://collector:4318/v1/traces",
            ),
            (
                "Postgres",
                "Postgres, pgvector",
                "Postgres, LangGraph",
                "S3 bucket",
                "Redis",
                "Postgres and Jaeger",
            ),
        ),
    ],
)
def test_store_names_follow_settings(settings: Settings, names: tuple[str, ...]) -> None:
    fields = ("database", "vectors", "checkpoints", "files", "queue", "traces")
    assert store_names(settings) == StoreNames(**dict(zip(fields, names, strict=True)))
