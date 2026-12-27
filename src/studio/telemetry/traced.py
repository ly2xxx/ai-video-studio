"""The studio's parts with a span around each call. They look the same from outside, so no other code knows of tracing.

A span has ids, counts, models, prices and outcomes. It never has a prompt, a document's text, an error's message or a
key, because traces are read by more people than runs are."""

import asyncio
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

from langgraph.errors import GraphBubbleUp
from langgraph.types import Command
from opentelemetry.trace import Span, Status, StatusCode, Tracer
from opentelemetry.util.types import AttributeValue

from studio.domain import EvidenceRef, ModelUsage, PolicyDecision, PolicyInput, VideoModelConfig
from studio.gateways.errors import ModelError
from studio.gateways.scripting import ScriptingGateway, ScriptReply, ScriptRequest
from studio.gateways.video import ProviderJob, VideoGateway, VideoGatewayError, VideoRequest
from studio.graph.nodes import StudioState
from studio.graph.runner import Node
from studio.policy import PolicyEngine
from studio.rag.index import Evidence
from studio.rag.loader import SourceDocument
from studio.store.run_store import RunStore
from studio.telemetry.run_context import in_run
from studio.worker.render_service import SceneRenderer


@contextmanager
def _span(tracer: Tracer, name: str, began: int | None = None) -> Iterator[Span]:
    with tracer.start_as_current_span(
        name, start_time=began, record_exception=False, set_status_on_exception=False
    ) as span:
        try:
            yield span
        except GraphBubbleUp:
            span.set_attribute("studio.outcome", "waits_for_a_person")
            raise
        except (Exception, asyncio.CancelledError) as error:  # a worker that stops cuts its calls off
            _failed(span, error.failure.kind if isinstance(error, VideoGatewayError) else type(error).__name__)
            raise


def _failed(span: Span, kind: str) -> None:
    span.set_attribute("error.type", kind)
    span.set_status(Status(StatusCode.ERROR))


def traced_nodes(tracer: Tracer) -> Callable[[Node], Node]:
    """For `build_graph`: each step of the workflow is a span, and what it does hangs from that."""

    def wrap(node: Node) -> Node:
        @wraps(node)  # LangGraph reads from the annotations where a step can lead
        def traced(state: StudioState) -> object:
            with in_run(state["run_id"]), _span(tracer, node.__name__) as span:
                result = node(state)
                if isinstance(result, Command):
                    span.set_attribute("studio.next", str(result.goto))
                return result

        return traced

    return wrap


class TracedEvidence:
    def __init__(self, evidence: Evidence, tracer: Tracer) -> None:
        self._evidence = evidence
        self._tracer = tracer

    def ingest(self, run_id: str, documents: Iterable[SourceDocument]) -> int:
        with _span(self._tracer, "evidence.ingest") as span:
            pieces = self._evidence.ingest(run_id, documents)
            span.set_attribute("studio.evidence.pieces", pieces)
            return pieces

    def retrieve(self, run_id: str, query: str, top_k: int = 6) -> tuple[EvidenceRef, ...]:
        with _span(self._tracer, "evidence.retrieve") as span:
            found = self._evidence.retrieve(run_id, query, top_k)
            span.set_attribute("studio.evidence.found", len(found))
            span.set_attribute("studio.evidence.scores", [reference.score for reference in found])
            return found


class TracedScripting:
    def __init__(self, gateway: ScriptingGateway, tracer: Tracer) -> None:
        self._gateway = gateway
        self._tracer = tracer

    def write(self, request: ScriptRequest) -> ScriptReply:
        with _span(self._tracer, "script.write") as span:
            span.set_attribute("studio.script_version", request.version)
            try:
                reply = self._gateway.write(request)
            except ModelError as error:
                _add_usage(span, error.usage)
                raise
            _add_usage(span, reply.usage)
            return reply


def _add_usage(span: Span, usage: ModelUsage | None) -> None:
    if usage is not None:
        span.set_attributes(
            {
                "gen_ai.request.model": usage.model,
                "gen_ai.usage.input_tokens": usage.prompt_tokens,
                "gen_ai.usage.output_tokens": usage.completion_tokens,
                "studio.cost_usd": float(usage.estimated_cost_usd),
            }
        )


class TracedPolicy:
    def __init__(self, engine: PolicyEngine, tracer: Tracer) -> None:
        self._engine = engine
        self._tracer = tracer

    def evaluate(self, policy_input: PolicyInput) -> PolicyDecision:
        with in_run(policy_input.run_id), _span(self._tracer, "policy.evaluate") as span:
            decision = self._engine.evaluate(policy_input)
            span.set_attributes(
                {
                    "studio.policy.allow": decision.allow,
                    "studio.policy.version": decision.policy_version,
                    "studio.policy.violated": [violation.rule for violation in decision.violations],
                    "studio.cost_usd": float(decision.estimated_render_cost_usd),
                }
            )
            return decision


class TracedVideo:
    def __init__(self, gateway: VideoGateway, video_model: VideoModelConfig, tracer: Tracer) -> None:
        self._gateway = gateway
        self._model = video_model
        self._tracer = tracer

    async def submit(self, request: VideoRequest) -> ProviderJob:
        with _span(self._tracer, "video.submit") as span:
            span.set_attribute("gen_ai.request.model", self._model.model)
            job = await self._gateway.submit(request)
            if job.failure is None:  # a refused clip costs nothing, however often it is handed in
                cost = request.duration_seconds * self._model.cost_per_second_usd
                span.set_attribute("studio.cost_usd", float(cost))
            return _tell(span, job)

    async def poll(self, provider_job_id: str) -> ProviderJob:
        """Only an answer that ends the waiting is worth a span: a clip is asked about every few seconds."""
        began = time.time_ns()
        try:
            job = await self._gateway.poll(provider_job_id)
        except VideoGatewayError as error:
            with _span(self._tracer, "video.poll", began) as span:
                _failed(span, error.failure.kind)
            raise
        if job.state != "running":
            with _span(self._tracer, "video.poll", began) as span:
                _tell(span, job)
        return job

    async def fetch(self, provider_job_id: str, destination: Path) -> None:
        with _span(self._tracer, "video.fetch"):
            await self._gateway.fetch(provider_job_id, destination)


def _tell(span: Span, job: ProviderJob) -> ProviderJob:
    span.set_attribute("studio.outcome", job.state)
    if job.failure is not None:
        _failed(span, job.failure.kind)
    return job


class TracedRenderer:
    """Has no span of its own. It says which scene the calls to the provider are for."""

    def __init__(self, renderer: SceneRenderer, store: RunStore) -> None:
        self._renderer = renderer
        self._store = store

    async def render_scene(self, job_id: str, attempt: int) -> float | None:
        job = await asyncio.to_thread(self._store.get_job, job_id)
        about: dict[str, AttributeValue] = {
            "studio.scene_id": job.scene_id,
            "studio.script_version": job.script_version,
            "studio.attempt": attempt,
            "studio.idempotency_key": job.idempotency_key,
        }
        with in_run(job.run_id, about):
            return await self._renderer.render_scene(job_id, attempt)
