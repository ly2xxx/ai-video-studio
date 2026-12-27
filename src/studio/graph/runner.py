"""Runs the workflow, in a worker."""

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, StateSnapshot

from studio.domain import ALLOWED_TRANSITIONS, RunStatus
from studio.gateways.catalog import UnknownProfile
from studio.gateways.errors import ModelError
from studio.graph.nodes import AGENT, NoEvidence, StudioNodes, StudioState
from studio.rag.loader import SourceError
from studio.store.run_lock import RunLock
from studio.store.run_store import RunStore, Step

STOPS_THE_RUN = (SourceError, NoEvidence, UnknownProfile, ModelError)
"""What a person can mend. After any other error the run stays where it is, for the next try."""

type StudioGraph = CompiledStateGraph[StudioState, None, StudioState, StudioState]


def build_graph(nodes: StudioNodes, checkpointer: BaseCheckpointSaver[str]) -> StudioGraph:
    graph = StateGraph(StudioState)
    graph.add_node("ingest_sources", nodes.ingest_sources)
    graph.add_node("retrieve_evidence", nodes.retrieve_evidence)
    graph.add_node("draft_or_revise_script", nodes.draft_or_revise_script)
    graph.add_node("evaluate_policy", nodes.evaluate_policy)
    graph.add_node("approval_gate", nodes.approval_gate)
    graph.add_node("dispatch_scene_renders", nodes.dispatch_scene_renders)
    graph.add_node("stop_without_render", nodes.stop_without_render)
    graph.add_edge(START, "ingest_sources")
    graph.add_edge("ingest_sources", "retrieve_evidence")
    graph.add_edge("retrieve_evidence", "draft_or_revise_script")
    graph.add_edge("draft_or_revise_script", "evaluate_policy")
    graph.add_edge("dispatch_scene_renders", END)
    graph.add_edge("stop_without_render", END)
    return graph.compile(checkpointer=checkpointer)


class WorkflowRunner:
    def __init__(self, store: RunStore, lock: RunLock, graph: StudioGraph) -> None:
        self._store = store
        self._lock = lock
        self._graph = graph

    def advance(self, run_id: str) -> None:
        """Go on as far as possible. Called twice, or with nothing to do, it changes nothing."""
        with self._lock(run_id):
            self._advance(run_id)

    def _advance(self, run_id: str) -> None:
        config: RunnableConfig = {"configurable": {"thread_id": run_id}}
        while self._can_go_on(run_id, snapshot := self._graph.get_state(config)):
            try:
                self._graph.invoke(_what_next(run_id, snapshot), config, durability="sync")
            except STOPS_THE_RUN as error:
                self._fail(run_id, self._graph.get_state(config).tasks[0].name, error)

    def _can_go_on(self, run_id: str, snapshot: StateSnapshot) -> bool:
        """There are steps left, and none of them waits for a person. (`snapshot.next` leaves out steps that were done
        when the process died, so it can be empty in the middle.)"""
        if not ALLOWED_TRANSITIONS[self._store.get_run(run_id).status]:
            return False
        if not snapshot.values:
            return True
        decided = all(self._store.get_review(run_id, wait.value) is not None for wait in snapshot.interrupts)
        return bool(snapshot.tasks) and decided

    def _fail(self, run_id: str, node: str, error: Exception) -> None:
        usage = error.usage if isinstance(error, ModelError) else None
        step = Step(actor=AGENT, node=node, event="run_failed", usage=usage)
        # What a model or a file wrote can be in it, and Postgres takes neither NUL nor half of a surrogate pair.
        reason = str(error).replace("\0", "\N{REPLACEMENT CHARACTER}").encode("utf-8", "replace").decode("utf-8")
        self._store.transition(run_id, RunStatus.FAILED, step, stop_reason=reason)


def _what_next(run_id: str, snapshot: StateSnapshot) -> StudioState | Command[None] | None:
    """Start, answer the question the graph waits with, or go on after a crash."""
    if not snapshot.values:
        return StudioState(run_id=run_id)
    if snapshot.interrupts:
        return Command(resume=snapshot.interrupts[0].value)
    return None
