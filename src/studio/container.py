"""Builds every part of the studio once, from the settings, and closes what has to be closed."""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field

from opentelemetry.sdk.trace import TracerProvider
from sqlalchemy import Engine, text

from studio.artifacts import ArtifactStore
from studio.artifacts.factory import make_artifact_store
from studio.ffmpeg import Ffmpeg
from studio.film.assembler import FilmAssembler
from studio.film.joiner import FfmpegJoiner
from studio.gateways.catalog import ModelCatalog, load_catalog
from studio.gateways.factory import make_embedding, make_scripting_gateway
from studio.gateways.scripting import ScriptingGateway
from studio.graph.checkpointer import open_checkpointer
from studio.graph.dispatcher import RenderDispatcher
from studio.graph.nodes import StudioNodes
from studio.graph.runner import WorkflowRunner, build_graph
from studio.graph.service import RunService
from studio.policy import YamlPolicyEngine, load_rules
from studio.rag.index import EvidenceIndex
from studio.rag.stores import make_vector_store
from studio.settings import Settings
from studio.store import Base, make_engine, make_session_factory
from studio.store.run_lock import make_run_lock
from studio.store.run_store import RunStore
from studio.telemetry.run_spans import RunSpans
from studio.telemetry.setup import make_exporters, open_tracing
from studio.telemetry.traced import TracedEvidence, TracedPolicy, TracedScripting, traced_nodes
from studio.worker.compensation import Compensator


@dataclass(frozen=True)
class Container:
    settings: Settings
    environ: Mapping[str, str] = field(repr=False)
    catalog: ModelCatalog
    store: RunStore
    artifacts: ArtifactStore
    service: RunService
    runner: WorkflowRunner
    compensator: Compensator
    dispatcher: RenderDispatcher
    tracing: TracerProvider
    traces: RunSpans
    checks: Mapping[str, Callable[[], None]]
    """What has to answer before the studio can work, by name. A check raises when it doesn't."""


@contextmanager
def open_container(settings: Settings, environ: Mapping[str, str], dispatcher: RenderDispatcher) -> Iterator[Container]:
    """`environ` holds the models' keys, under the names that the catalog gives."""
    catalog = load_catalog(settings.model_catalog)
    engine = make_engine(settings)
    try:
        if engine.dialect.name == "sqlite":
            Base.metadata.create_all(engine)  # Postgres has migrations
        sessions = make_session_factory(engine)
        traces = RunSpans(sessions)
        with (
            open_checkpointer(settings) as checkpointer,
            open_tracing([traces, *make_exporters(settings)]) as tracing,
        ):
            tracer = tracing.get_tracer("studio")
            store = RunStore(sessions)
            artifacts = make_artifact_store(settings)
            embedding = catalog.embedding_profile(settings.embedding_profile)

            def scripting(profile_id: str) -> ScriptingGateway:
                return TracedScripting(make_scripting_gateway(catalog.scripting_profile(profile_id), environ), tracer)

            policy = TracedPolicy(YamlPolicyEngine(load_rules(settings.policy_file)), tracer)
            index = EvidenceIndex(make_vector_store(engine, embedding), make_embedding(embedding, environ))
            lock = make_run_lock(engine)
            nodes = StudioNodes(
                store=store,
                artifacts=artifacts,
                index=TracedEvidence(index, tracer),
                scripting=scripting,
                policy=policy,
                dispatcher=dispatcher,
                assembler=FilmAssembler(artifacts, FfmpegJoiner(Ffmpeg(settings.ffmpeg))),
            )
            runner = WorkflowRunner(store, lock, build_graph(nodes, checkpointer, wrap=traced_nodes(tracer)))
            yield Container(
                settings=settings,
                environ=environ,
                catalog=catalog,
                store=store,
                artifacts=artifacts,
                service=RunService(store, artifacts, policy, dispatcher),
                runner=runner,
                compensator=Compensator(store, artifacts, lock),
                dispatcher=dispatcher,
                tracing=tracing,
                traces=traces,
                checks={"database": lambda: _ask(engine), "artifact store": artifacts.check},
            )
    finally:
        engine.dispose()


def _ask(engine: Engine) -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
