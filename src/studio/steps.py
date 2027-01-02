"""A run told step by step: what each step changed, what its trace saw, and where it all went.

Nothing here is saved. The audit trail, the scripts, the spans and the checkpoints hold it already; this puts them side
by side."""

from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal, cast

from pydantic import Field

from studio.artifacts import clip_key, film_key, sources_prefix
from studio.domain import (
    ApprovalGrant,
    AuditEvent,
    CompensationTask,
    DomainModel,
    EvidenceRef,
    FilmRun,
    FilmScript,
    PolicyDecision,
    RenderJob,
    RenderResult,
    ScriptReview,
    StateChange,
    Text,
    UtcTime,
)
from studio.graph.nodes import AGENT
from studio.graph.runner import Bookmark
from studio.settings import Settings
from studio.store.changes import BOOKKEEPING
from studio.store.tables import (
    ApprovalRow,
    AuditEventRow,
    Base,
    Body,
    CompensationTaskRow,
    EvidenceRow,
    PolicyDecisionRow,
    RenderJobRow,
    RenderResultRow,
    ReviewCommandRow,
    RunRow,
    RunSpanRow,
    ScriptRow,
)
from studio.telemetry.run_spans import SpanView

type StoreKind = Literal["database", "vectors", "checkpoints", "files", "queue", "traces"]


class ObjectChange(DomainModel):
    """One object before a step and after it, without what is only bookkeeping."""

    model: Text
    key: Text | None
    """Which one of its kind: a scene, a version of the script, an id. There is one run, so it has none."""
    table: Text
    is_new: bool
    """A new row. Otherwise a row was changed."""
    before: Body | None
    """For a new version of the script, the version before it."""
    after: Body


class StoreWrite(DomainModel):
    store: StoreKind
    place: Text
    """A table, the beginning of a file's key, or a name in the queue."""
    count: Annotated[int, Field(ge=1)] | None
    """None where nobody has counted."""
    what: Literal["new", "changed"]


class StoreNames(DomainModel):
    """What each store is in this studio."""

    database: Text
    vectors: Text
    checkpoints: Text
    files: Text
    queue: Text
    traces: Text


class RunStep(DomainModel):
    number: Annotated[int, Field(ge=1)]
    node: Text
    """A step of the workflow, or `render_scene`, `compensate` or `api`."""
    actor: Text
    began_at: UtcTime
    ended_at: UtcTime
    waits: bool
    """It ended with a question to a person."""
    events: tuple[Text, ...]
    objects: tuple[ObjectChange, ...]
    spans: tuple[SpanView, ...]
    """The earliest first."""
    bookmark: Bookmark | None
    """Where the workflow goes on after this step."""
    writes: tuple[StoreWrite, ...]


class RunSteps(DomainModel):
    run_id: Text
    stores: StoreNames
    steps: tuple[RunStep, ...]


def store_names(settings: Settings) -> StoreNames:
    in_memory = "memory"
    is_postgres = settings.database_url.get_secret_value().startswith("postgresql")
    database = "Postgres" if is_postgres else "SQLite"
    return StoreNames(
        database=database,
        vectors="Postgres, pgvector" if is_postgres else in_memory,
        checkpoints="Postgres, LangGraph" if is_postgres else in_memory,
        files="S3 bucket" if settings.s3_bucket else in_memory,
        queue="Redis" if settings.redis_url else in_memory,
        traces=f"{database} and Jaeger" if settings.otlp_endpoint else database,
    )


def build_run_steps(
    run_id: str,
    *,
    events: Sequence[AuditEvent],
    scripts: Sequence[FilmScript],
    spans: Sequence[SpanView],
    bookmarks: Sequence[Bookmark],
    settings: Settings,
    vector_table_name: str,
) -> RunSteps:
    """`events` and `spans` with the earliest first. `scripts` has every version that the events name."""
    memory, drafts = _Memory(scripts), _group(events)
    _attach_spans(drafts, spans)
    _place_bookmarks(drafts, bookmarks)
    steps = []
    for number, draft in enumerate(drafts, start=1):
        draft.objects = memory.take(draft.events)
        follower = drafts[number].node if number < len(drafts) else None
        steps.append(
            RunStep(
                number=number,
                node=draft.node,
                actor=draft.events[0].actor if draft.events else AGENT,
                began_at=draft.began,
                ended_at=draft.ended,
                waits=draft.waits,
                events=tuple(event.event for event in draft.events),
                objects=draft.objects,
                spans=tuple(draft.spans),
                bookmark=draft.bookmarks[-1] if draft.bookmarks else None,
                writes=tuple(_writes(run_id, draft, follower, vector_table_name)),
            )
        )
    return RunSteps(run_id=run_id, stores=store_names(settings), steps=tuple(steps))


class _Draft:
    """A step while its parts are being collected."""

    def __init__(self, node: str) -> None:
        self.node = node
        self.events: list[AuditEvent] = []
        self.spans: list[SpanView] = []
        self.bookmarks: list[Bookmark] = []
        self.objects: tuple[ObjectChange, ...] = ()
        self.waits = False

    @property
    def began(self) -> datetime:
        return min([*(event.at for event in self.events), *(span.started_at for span in self.spans)])

    @property
    def ended(self) -> datetime:
        return max([*(event.at for event in self.events), *map(_end_of, self.spans)])


def _end_of(span: SpanView) -> datetime:
    return span.started_at + timedelta(milliseconds=span.duration_ms)


def _group(events: Sequence[AuditEvent]) -> list[_Draft]:
    """Neighbours of one node are one step. What a person decides belongs to the gate that waits for it."""
    drafts: list[_Draft] = []
    for event in events:
        node = "approval_gate" if event.node == "api" and event.event.startswith("review_") else event.node
        if not drafts or drafts[-1].node != node:
            drafts.append(_Draft(node))
        drafts[-1].events.append(event)
    return drafts


_BY_A_PART = {
    "video.submit": "render_scene",
    "video.poll": "render_scene",
    "video.fetch": "render_scene",
    "policy.evaluate": "api",  # when a person resumes a scene
}
"""The spans that hang from no step of the workflow, and who makes them."""
_OUTSIDE_THE_GRAPH = frozenset({"api", "render_scene", "compensate"})


def _attach_spans(drafts: list[_Draft], spans: Sequence[SpanView]) -> None:
    """Node and time say where a span belongs: most events of a render are saved outside any span, so they can't."""
    known = {span.id: span for span in spans}
    homes: dict[str, _Draft] = {}
    for span in spans:
        top = span
        while top.parent_id in known:
            top = known[top.parent_id]
        if top.id not in homes:
            homes[top.id] = _home_of(top, drafts)
        homes[top.id].spans.append(span)
        if span is top:
            homes[top.id].waits = top.attributes.get("studio.outcome") == "waits_for_a_person"


def _home_of(top: SpanView, drafts: list[_Draft]) -> _Draft:
    """The first step of its node that saved something afterwards. One that saved nothing, or not yet, stands by
    itself, unless the step before it is of the same node."""
    node = _BY_A_PART.get(top.name, top.name)
    for draft in drafts:
        if draft.node == node and draft.events and draft.events[-1].at >= top.started_at:
            return draft
    place = next((place for place, draft in enumerate(drafts) if draft.began > top.started_at), len(drafts))
    if place == 0 or drafts[place - 1].node != node:
        drafts.insert(place, _Draft(node))
        return drafts[place]
    return drafts[place - 1]


def _place_bookmarks(drafts: Sequence[_Draft], bookmarks: Sequence[Bookmark]) -> None:
    """A checkpoint is written at the end of a step, and two when the workflow starts."""
    of_the_graph = [draft for draft in drafts if draft.node not in _OUTSIDE_THE_GRAPH]
    for bookmark in bookmarks:
        begun = [draft for draft in of_the_graph if draft.began <= bookmark.at] or of_the_graph[:1]
        for draft in begun[-1:]:
            draft.bookmarks.append(bookmark)


def _writes(run_id: str, draft: _Draft, follower: str | None, vector_table: str) -> Iterator[StoreWrite]:
    """What the step put where. The audit trail tells of the rows; the rest follows from what its events mean."""
    happened = Counter(event.event for event in draft.events)
    for (table, is_new), count in Counter((change.table, change.is_new) for change in draft.objects).items():
        yield StoreWrite(store="database", place=table, count=count, what="new" if is_new else "changed")
    if draft.events:
        yield _new("database", AuditEventRow.__tablename__, len(draft.events))
    if happened["sources_read"]:
        pieces = [span.attributes.get("studio.evidence.pieces") for span in draft.spans]
        yield _new("vectors", vector_table, next((count for count in pieces if isinstance(count, int) and count), None))
    if draft.bookmarks:
        yield _new("checkpoints", "checkpoints", len(draft.bookmarks))
    if happened["run_created"]:
        yield _new("files", sources_prefix(run_id), None)
    if clips := happened["clip_stored"]:
        yield _new("files", _folder_of(clip_key(run_id, "any")), clips)
    if draft.node == "assemble_film" and follower == "finalize":
        yield _new("files", _folder_of(film_key(run_id, 1)), 2)  # the film and its captions
    decisions = sum(count for event, count in happened.items() if event.startswith("review_"))
    if happened["run_created"] or decisions or (draft.node == "render_scene" and follower == "assemble_film"):
        yield _new("queue", f"advance:{run_id}", 1)
    for job_id, attempt in _ordered_renders(draft):
        yield _new("queue", f"render:{job_id}:{attempt}", 1)
    if draft.spans:
        yield _new("traces", RunSpanRow.__tablename__, len(draft.spans))


def _folder_of(key: str) -> str:
    return key.rpartition("/")[0] + "/"


def _new(store: StoreKind, place: str, count: int | None) -> StoreWrite:
    return StoreWrite(store=store, place=place, count=count, what="new")


def _ordered_renders(draft: _Draft) -> Iterator[tuple[str, int]]:
    """Each job and attempt that was queued: a new job at once, a retry when its time comes."""
    jobs = {change.key: change for change in draft.objects if change.model == RenderJob.__name__}
    for change in jobs.values():
        if change.is_new:
            yield change.after["id"], 1
    for told in (told for event in draft.events for told in event.changes):
        kind, _, rest = told.field.partition(".")
        scene, _, field = rest.partition(".")
        if kind == "render_jobs" and field == "attempt" and scene in jobs:
            yield jobs[scene].after["id"], cast(int, told.after)


type _Name = tuple[str, str | None]
"""A kind of object, and which one."""

_KINDS: Mapping[str, tuple[type[DomainModel], type[Base]]] = {
    "run": (FilmRun, RunRow),
    "evidence": (EvidenceRef, EvidenceRow),
    "script": (FilmScript, ScriptRow),
    "policy_decision": (PolicyDecision, PolicyDecisionRow),
    "review": (ScriptReview, ReviewCommandRow),
    "approval": (ApprovalGrant, ApprovalRow),
    "render_jobs": (RenderJob, RenderJobRow),
    "render_results": (RenderResult, RenderResultRow),
    "compensation_tasks": (CompensationTask, CompensationTaskRow),
}
_RUN: _Name = ("run", None)
_NEVER_TOLD = {"evidence": BOOKKEEPING | {"quote"}}


class _Memory:
    """Every object as it is after the events so far."""

    def __init__(self, scripts: Sequence[FilmScript]) -> None:
        self._scripts = {script.version: script for script in scripts}
        self._now: dict[_Name, Body] = {}

    def take(self, events: Sequence[AuditEvent]) -> tuple[ObjectChange, ...]:
        """What these events change. An object that ends as it began is left out."""
        before: dict[_Name, Body | None] = {}
        new: set[_Name] = set()
        for change in (change for event in events for change in event.changes):
            for name, body, is_new in self._read(change):
                before.setdefault(name, self._earlier(name, is_new=is_new))
                if is_new:
                    new.add(name)
                self._now[name] = body
        return tuple(
            ObjectChange(
                model=_KINDS[name[0]][0].__name__,
                key=name[1],
                table=_KINDS[name[0]][1].__tablename__,
                is_new=name in new,
                before=old,
                after=self._now[name],
            )
            for name, old in before.items()
            if old != self._now[name]
        )

    def _read(self, change: StateChange) -> Iterator[tuple[_Name, Body, bool]]:
        """The objects that one line of the audit trail is about, as they are afterwards, and whether they are new."""
        kind, _, rest = change.field.partition(".")
        key, _, field = rest.partition(".")
        if kind == "evidence":
            for found in cast(list[Body], change.after):
                yield (kind, found["id"]), _whole(kind, found), True
        elif kind not in _KINDS:
            run = self._now.get(_RUN)
            yield _RUN, (run or _whole("run", {})) | {change.field: change.after}, run is None
            if change.field == "script_version" and (script := self._scripts.get(cast(int, change.after))):
                yield ("script", str(script.version)), _whole("script", script.model_dump(mode="json")), True
        elif field:
            yield (kind, key), self._now[kind, key] | {field: change.after}, False
        else:
            body = cast(Body, change.after)
            yield (kind, key or self._version_of(kind, body)), _whole(kind, body), True

    def _version_of(self, kind: str, body: Body) -> str:
        """The script that somebody decided about. The rules always judge the run's current one."""
        about = {"policy_decision": self._now.get(_RUN, {}), "review": body.get("command", {})}.get(kind, body)
        return str(about["script_version"])

    def _earlier(self, name: _Name, *, is_new: bool) -> Body | None:
        kind, key = name
        if kind == "script":
            return self._now.get((kind, str(int(key or 0) - 1)))
        return None if is_new else self._now.get(name)


def _whole(kind: str, body: Mapping[str, Any]) -> Body:
    """All fields of the model, with None for what nobody has told."""
    hidden = _NEVER_TOLD.get(kind, BOOKKEEPING)
    return {field: body.get(field) for field in _KINDS[kind][0].model_fields if field not in hidden}
