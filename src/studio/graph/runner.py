"""Runs the workflow, in a worker."""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from itertools import takewhile
from typing import Protocol

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot

from studio.artifacts import ArtifactNotFound
from studio.domain import (
    ALLOWED_TRANSITIONS,
    DomainModel,
    InvalidTransition,
    RunStatus,
    Text,
    UtcTime,
    clips_that_count,
    storable,
    utc_now,
)
from studio.film.joiner import AssemblyFailed
from studio.gateways.catalog import UnknownProfile
from studio.gateways.errors import ModelError, ModelUnavailable
from studio.graph.nodes import AGENT, NoEvidence, RunIsOver, StudioNodes, StudioState
from studio.rag.loader import SourceError
from studio.store.run_lock import RunLock
from studio.store.run_store import RunStore, Step

log = logging.getLogger(__name__)

STOPS_THE_RUN = (ArtifactNotFound, SourceError, NoEvidence, UnknownProfile, ModelError, AssemblyFailed)
"""What a person can mend, or nobody can. After any other error the run stays where it is, for the next try."""

MODEL_UNAVAILABLE = "model_unavailable"
MODEL_PATIENCE = timedelta(minutes=30)
"""How long a run waits for a model that can't be reached or is too busy. The recovery asks again every minute."""

type StudioGraph = CompiledStateGraph[StudioState, None, StudioState, StudioState]


class Bookmark(DomainModel):
    """One checkpoint. Besides this it holds the run's id, and nothing else."""

    at: UtcTime
    next: Text | None
    """The step that comes next. None: there is none left."""


class Node(Protocol):
    """One step of the workflow."""

    __name__: str

    def __call__(self, state: StudioState) -> object: ...


def _as_it_is(node: Node) -> Node:
    return node


def build_graph(
    nodes: StudioNodes, checkpointer: BaseCheckpointSaver[str], wrap: Callable[[Node], Node] = _as_it_is
) -> StudioGraph:
    """`wrap` gets every step, so that a trace can go around it."""
    graph = StateGraph(StudioState)
    steps: tuple[Node, ...] = (
        nodes.ingest_sources,
        nodes.retrieve_evidence,
        nodes.draft_or_revise_script,
        nodes.evaluate_policy,
        nodes.approval_gate,
        nodes.dispatch_scene_renders,
        nodes.assemble_film,
        nodes.finalize,
        nodes.stop_without_render,
    )
    for step in steps:
        graph.add_node(step.__name__, wrap(step))
    graph.add_edge(START, "ingest_sources")
    graph.add_edge("ingest_sources", "retrieve_evidence")
    graph.add_edge("retrieve_evidence", "draft_or_revise_script")
    graph.add_edge("draft_or_revise_script", "evaluate_policy")
    graph.add_edge("dispatch_scene_renders", "assemble_film")
    graph.add_edge("assemble_film", "finalize")
    graph.add_edge("finalize", END)
    graph.add_edge("stop_without_render", END)
    return graph.compile(checkpointer=checkpointer, interrupt_before=["assemble_film"])


class WorkflowRunner:
    def __init__(
        self, store: RunStore, lock: RunLock, graph: StudioGraph, clock: Callable[[], datetime] = utc_now
    ) -> None:
        self._store = store
        self._lock = lock
        self._graph = graph
        self._clock = clock

    def advance(self, run_id: str) -> None:
        """Go on as far as possible. Called twice, or with nothing to do, it changes nothing."""
        with self._lock(run_id):
            try:
                self._advance(run_id)
            except (RunIsOver, InvalidTransition) as error:
                if isinstance(error, InvalidTransition) and ALLOWED_TRANSITIONS[error.current]:
                    raise
                log.info("run %s was stopped while it went on", run_id)

    def bookmarks(self, run_id: str) -> tuple[Bookmark, ...]:
        """Every checkpoint of a run, the earliest first."""
        config: RunnableConfig = {"configurable": {"thread_id": run_id}}
        found = (
            Bookmark(at=datetime.fromisoformat(snapshot.created_at), next=next(iter(snapshot.next), None))
            for snapshot in self._graph.get_state_history(config)
            if snapshot.created_at is not None
        )
        return tuple(reversed(list(found)))

    def _advance(self, run_id: str) -> None:
        config: RunnableConfig = {"configurable": {"thread_id": run_id}}
        while self._can_go_on(run_id, snapshot := self._graph.get_state(config)):
            try:
                self._graph.invoke(_what_next(run_id, snapshot), config, durability="sync")
            except STOPS_THE_RUN as error:
                node = self._graph.get_state(config).tasks[0].name
                if isinstance(error, ModelUnavailable) and self._may_wait(run_id):
                    log.warning("run %s waits for a model: %s", run_id, error)
                    self._store.record_event(
                        run_id, Step(actor=AGENT, node=node, event=MODEL_UNAVAILABLE, usage=error.usage)
                    )
                    return
                self._fail(run_id, node, error)

    def _may_wait(self, run_id: str) -> bool:
        """The outage began with the first of the last events that all say so. Any other event is progress."""
        newest_first = reversed(self._store.list_events(run_id))
        outage = list(takewhile(lambda event: event.event == MODEL_UNAVAILABLE, newest_first))
        return not outage or self._clock() - outage[-1].at < MODEL_PATIENCE

    def _can_go_on(self, run_id: str, snapshot: StateSnapshot) -> bool:
        """There are steps left, and they wait neither for a person nor for clips. (`snapshot.next` leaves out steps
        that were done when the process died, so it can be empty in the middle.)"""
        run = self._store.get_run(run_id)
        if run.status is RunStatus.HUMAN_TAKEOVER or not ALLOWED_TRANSITIONS[run.status]:
            return False
        if not snapshot.tasks:
            return True  # it hasn't begun, or an older workflow ended where this one goes on
        if [task.name for task in snapshot.tasks] == ["assemble_film"]:
            return self._has_all_clips(run_id)
        return all(self._store.get_review(run_id, wait.value) is not None for wait in snapshot.interrupts)

    def _has_all_clips(self, run_id: str) -> bool:
        clips = clips_that_count(self._store.list_jobs(run_id), self._store.list_results(run_id))
        return all(scene.id in clips for scene in self._store.get_script(run_id).scenes)

    def _fail(self, run_id: str, node: str, error: Exception) -> None:
        usage = error.usage if isinstance(error, ModelError) else None
        step = Step(actor=AGENT, node=node, event="run_failed", usage=usage)
        self._store.transition(run_id, RunStatus.FAILED, step, stop_reason=storable(str(error)))


def _what_next(run_id: str, snapshot: StateSnapshot) -> StudioState | Command[None] | None:
    """Start, answer the question the graph waits with, or go on after a crash."""
    if not snapshot.tasks:
        return StudioState(run_id=run_id)
    if snapshot.interrupts:
        return Command(resume=snapshot.interrupts[0].value)
    return None
