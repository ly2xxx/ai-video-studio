"""A whole studio in memory: real store, retrieval, policy and graph, with a writer and a queue that remember."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import Engine

from studio.artifacts import InMemoryArtifactStore
from studio.domain import ApproveScript, FilmRun, ReviewCommand, RunStatus
from studio.film.assembler import FilmAssembler
from studio.film.joiner import Clip
from studio.gateways.catalog import MockEmbedding
from studio.gateways.mock_scripting import MockScriptingGateway
from studio.gateways.scripting import ScriptingGateway, ScriptReply, ScriptRequest
from studio.graph.nodes import StudioNodes
from studio.graph.runner import WorkflowRunner, build_graph
from studio.graph.service import NewRun, RunService, SourceFile
from studio.policy import PolicyRules, YamlPolicyEngine, load_rules
from studio.rag.embeddings import HashEmbedding
from studio.rag.index import EvidenceIndex
from studio.rag.stores import make_vector_store
from studio.store import make_session_factory
from studio.store.run_lock import make_run_lock
from studio.store.run_store import RunStore
from tests.builders import make_video_model
from tests.graph.queue import Queue

SNAILS = SourceFile(name="snails.md", data=b"A snail carries its shell and crosses the road slowly.")


class BytesJoiner:
    """A film of a few bytes: what was joined, and how."""

    def __init__(self) -> None:
        self.error: Exception | None = None

    def join(self, clips: Sequence[Clip], resolution: str, destination: Path) -> None:
        if self.error is not None:
            raise self.error
        parts = [f"{clip.path.read_bytes().decode()} for {clip.seconds:g}s" for clip in clips]
        destination.write_text(f"{resolution}: {', '.join(parts)}")


class Writer:
    def __init__(self) -> None:
        self.requests: list[ScriptRequest] = []
        self.error: Exception | None = None

    def write(self, request: ScriptRequest) -> ScriptReply:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return MockScriptingGateway().write(request)


class Studio:
    def __init__(
        self,
        engine: Engine,
        checkpointer: BaseCheckpointSaver[str] | None = None,
        rules: PolicyRules | None = None,
    ) -> None:
        self._engine = engine
        self.store = RunStore(make_session_factory(engine))
        self.lock = make_run_lock(engine)
        self.queue, self.writer, self.joiner = Queue(), Writer(), BytesJoiner()
        self.checkpointer = checkpointer or InMemorySaver()
        self.artifacts = InMemoryArtifactStore()
        profile = MockEmbedding(kind="mock", id="mock", dimensions=64)
        self.index = EvidenceIndex(make_vector_store(engine, profile), HashEmbedding(dimensions=64))
        self.policy = YamlPolicyEngine(rules or load_rules())
        self.restart()

    def restart(self) -> None:
        """Another process: only the database, the files and the checkpoints are still there."""
        self._engine.dispose()
        assembler = FilmAssembler(self.artifacts, self.joiner)
        nodes = StudioNodes(self.store, self.artifacts, self.index, self._gateway, self.policy, self.queue, assembler)
        self.graph = build_graph(nodes, self.checkpointer)
        self.service = RunService(self.store, self.artifacts, self.policy, self.queue)
        self.runner = WorkflowRunner(self.store, self.lock, self.graph)

    def _gateway(self, profile_id: str) -> ScriptingGateway:
        assert profile_id == "mock"
        return self.writer

    def create(self, *sources: SourceFile, **fields: Any) -> FilmRun:
        defaults = {"brief": "How does a snail cross the road?", "script_model": "mock"}
        request = NewRun(**defaults | {"video_model": make_video_model()} | fields)
        return self.service.start(request, sources, actor="mara")

    def start(self, *sources: SourceFile, **fields: Any) -> FilmRun:
        """A run, taken as far as it goes by itself."""
        run = self.create(*(sources or [SNAILS]), **fields)
        self.runner.advance(run.id)
        return self.store.get_run(run.id)

    def review(self, run: FilmRun, command: ReviewCommand) -> FilmRun:
        self.service.review(run.id, command, "mara")
        self.runner.advance(run.id)
        return self.store.get_run(run.id)

    def events(self, run: FilmRun) -> list[str]:
        return [event.event for event in self.store.list_events(run.id)]


def approve(version: int = 1) -> ApproveScript:
    return ApproveScript(script_version=version)


def assert_rendering(studio: Studio, run: FilmRun, version: int) -> None:
    """Each scene of the approved version has one job, and each job was asked for."""
    assert run.status is RunStatus.RENDERING
    jobs = studio.store.list_jobs(run.id)
    scenes = studio.store.get_script(run.id, version).scenes
    assert [(job.scene_id, job.script_version) for job in jobs] == [(scene.id, version) for scene in scenes]
    assert set(studio.queue.renders) == {job.id for job in jobs}
