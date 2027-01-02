"""How the steps of a run are put together from what is saved of it."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

import pytest

from studio.domain import AuditEvent, DomainModel, StateChange
from studio.graph.runner import Bookmark
from studio.settings import Settings
from studio.steps import ObjectChange, RunStep, StoreNames, build_run_steps, store_names
from studio.store.changes import state_changes
from studio.store.tables import EvidenceRow, RenderJobRow, RunRow, ScriptRow
from studio.telemetry.run_spans import SpanView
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


# Spans


def span(name: str, second: float, seconds: float = 0.1, parent: str | None = None, **attributes: Any) -> SpanView:
    return SpanView(
        id=f"{name}-{second}",
        parent_id=parent,
        name=name,
        started_at=at(second),
        duration_ms=seconds * 1000,
        status="ok",
        attributes=attributes,
    )


def test_attaches_spans_with_their_children_and_maps_video() -> None:
    trail = Trail()
    trail.add("ingest_sources", "sources_read", second=10)
    trail.add("render_scene", "render_submitted", second=20)
    trail.add("assemble_film", "assembling_started", second=30)
    top, below = span("video.submit", 19, 2), span("video.poll", 19.5, parent="video.submit-19")
    deeper = span("anything", 19.6, parent=below.id)
    read, film = span("ingest_sources", 9), span("assemble_film", 29.5, 5)
    steps = steps_of(trail, spans=[read, top, below, deeper, film])
    assert [step.spans for step in steps] == [(read,), (top, below, deeper), (film,)]
    assert (steps[1].began_at, steps[1].ended_at) == (at(19), at(21))
    assert steps[2].ended_at == at(34.5)


def test_spans_go_to_the_step_that_follows_them_when_a_node_runs_twice() -> None:
    trail = Trail()
    for second, node in ((1, "evaluate_policy"), (5, "approval_gate"), (6, "evaluate_policy"), (9, "approval_gate")):
        trail.add(node, "something", second=second)
    spans = [span("evaluate_policy", 0.9), span("approval_gate", 2), span("evaluate_policy", 5.9)]
    assert [step.spans for step in steps_of(trail, spans=spans)] == [(spans[0],), (spans[1],), (spans[2],), ()]


def test_spans_of_the_api_belong_to_the_person_who_resumes() -> None:
    trail = created()
    trail.add("render_scene", "human_takeover", actor="worker", second=5)
    trail.add("api", "scene_resumed", actor="mara", second=9)
    judged = span("policy.evaluate", 8.9)
    assert [step.spans for step in steps_of(trail, spans=[judged])] == [(), (), (judged,)]


def test_spans_without_step_become_their_own_step() -> None:
    trail = Trail()
    trail.add("ingest_sources", "sources_read", second=10)
    trail.add("assemble_film", "assembling_started", second=20)
    orphan = span("orphan", 10.5)
    steps = steps_of(trail, spans=[orphan])
    assert [step.node for step in steps] == ["ingest_sources", "orphan", "assemble_film"]
    alone = steps[1]
    assert (alone.events, alone.objects, alone.spans, alone.actor) == ((), (), (orphan,), "agent")
    assert (alone.began_at, alone.ended_at) == (at(10.5), at(10.6))


def test_spans_that_have_saved_nothing_yet_stay_with_the_step_before_them() -> None:
    trail = Trail()
    trail.add("render_scene", "render_ordered", second=10)
    sent = span("video.submit", 10.1)
    assert [step.spans for step in steps_of(trail, spans=[sent])] == [(sent,)]


def test_waits_uses_last_top_span() -> None:
    waits: dict[str, Any] = {"studio.outcome": "waits_for_a_person"}
    asks = span("approval_gate", 2, **waits)
    acts = span("approval_gate", 8.9)
    trail = Trail()
    trail.add("evaluate_policy", "approval_requested", second=1)
    evaluated, gate = steps_of(trail, spans=[asks])
    assert (evaluated.waits, gate.waits, gate.node) == (False, True, "approval_gate")
    trail.add("approval_gate", "script_approved", second=9)
    evaluated, gate = steps_of(trail, spans=[asks, acts])
    assert (gate.waits, gate.spans) == (False, (asks, acts))


# Bookmarks


def test_bookmarks_go_to_last_begun_step() -> None:
    trail = Trail()
    trail.add("api", "run_created", second=1)
    for second, node in (
        (10, "ingest_sources"),
        (20, "dispatch_scene_renders"),
        (21, "render_scene"),
        (30, "finalize"),
    ):
        trail.add(node, "something", second=second)
    marks = [
        Bookmark(at=at(second), next=following)
        for second, following in ((9, "ingest_sources"), (10.5, "a"), (21.5, "b"), (30.1, "c"), (30.5, None))
    ]
    steps = steps_of(trail, bookmarks=marks)
    assert [step.bookmark for step in steps] == [None, marks[1], marks[2], None, marks[4]]
    counts = [[write.count for write in step.writes if write.store == "checkpoints"] for step in steps]
    assert counts == [[], [2], [1], [], [2]]
    assert all(step.bookmark is None for step in steps_of(trail))


def test_bookmarks_without_any_step_are_left_out() -> None:
    assert steps_of(Trail(), bookmarks=[Bookmark(at=NOW, next=None)]) == ()


# Writes


def test_writes_include_database_vectors_files_queue_and_traces() -> None:
    def put(step: RunStep) -> list[tuple[str, str, int | None, str]]:
        return [(write.store, write.place, write.count, write.what) for write in step.writes]

    trail = created()
    trail.add("ingest_sources", "drafting_started", StateChange(field="status", before="created", after="drafting"))
    trail.add("ingest_sources", "sources_read")
    trail.add("api", "review_edit", actor="mara")
    trail.add("dispatch_scene_renders", "renders_planned", whole("render_jobs.s01", make_job()))
    attempt = StateChange(field="render_jobs.s01.attempt", before=1, after=2)
    trail.add("render_scene", "retry_with_same_idempotency_key", attempt, actor="worker")
    trail.add("render_scene", "clip_stored", actor="worker")
    trail.add("assemble_film", "assembling_started")
    trail.add("finalize", "film_completed")
    read = span("ingest_sources", 1.9)
    pieces = span("evidence.ingest", 1.95, parent=read.id, **{"studio.evidence.pieces": 7})
    steps = steps_of(trail, spans=[read, pieces])
    assert [put(step) for step in steps] == [
        [
            ("database", "runs", 1, "new"),
            ("database", "audit_events", 1, "new"),
            ("files", f"runs/{RUN_ID}/sources/", None, "new"),
            ("queue", f"advance:{RUN_ID}", 1, "new"),
        ],
        [
            ("database", "runs", 1, "changed"),
            ("database", "audit_events", 2, "new"),
            ("vectors", "data_evidence_test", 7, "new"),
            ("traces", "run_spans", 2, "new"),
        ],
        [("database", "audit_events", 1, "new"), ("queue", f"advance:{RUN_ID}", 1, "new")],
        [
            ("database", "render_jobs", 1, "new"),
            ("database", "audit_events", 1, "new"),
            ("queue", "render:job-1:1", 1, "new"),
        ],
        [
            ("database", "render_jobs", 1, "changed"),
            ("database", "audit_events", 2, "new"),
            ("files", f"runs/{RUN_ID}/clips/", 1, "new"),
            ("queue", f"advance:{RUN_ID}", 1, "new"),
            ("queue", "render:job-1:2", 1, "new"),
        ],
        [("database", "audit_events", 1, "new"), ("files", f"runs/{RUN_ID}/film/", 2, "new")],
        [("database", "audit_events", 1, "new")],
    ]


def test_writes_of_a_film_that_was_not_joined_name_no_film() -> None:
    trail = Trail()
    trail.add("assemble_film", "run_failed")
    assert {write.store for write in steps_of(trail)[0].writes} == {"database"}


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
