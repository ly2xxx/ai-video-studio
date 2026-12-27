"""On SQLite, and on Postgres when there is one."""

from opentelemetry.sdk.trace.export import SpanExportResult
from sqlalchemy import Engine

from studio.store import Base, make_session_factory
from studio.telemetry.run_context import in_run
from studio.telemetry.run_spans import RunSpans
from tests.builders import RUN_ID
from tests.telemetry.spans import Recorder


def test_a_trace_is_read_back_from_the_earliest_step_on(engine: Engine) -> None:
    seen, traces = Recorder(), RunSpans(make_session_factory(engine))
    with in_run(RUN_ID):
        with seen.tracer.start_as_current_span("first") as first:
            first.set_attribute("studio.evidence.scores", [0.5, 0.25])
            with seen.tracer.start_as_current_span("inside"):
                pass
        with seen.tracer.start_as_current_span("second"):
            pass
    assert traces.export(seen.spans) is SpanExportResult.SUCCESS
    trace = traces.trace(RUN_ID)
    step, inside, second = trace.spans
    assert [span.name for span in trace.spans] == ["first", "inside", "second"]
    assert (step.parent_id, inside.parent_id, second.parent_id) == (None, step.id, None)
    assert step.attributes == {"studio.evidence.scores": [0.5, 0.25]}
    assert step.duration_ms >= inside.duration_ms >= 0


def test_a_run_nobody_traced_has_an_empty_trace(engine: Engine) -> None:
    assert RunSpans(make_session_factory(engine)).trace(RUN_ID).spans == ()


def test_a_database_that_is_away_costs_the_spans_and_nothing_else(engine: Engine) -> None:
    seen = Recorder()
    with in_run(RUN_ID), seen.tracer.start_as_current_span("step"):
        pass
    Base.metadata.drop_all(engine)
    assert RunSpans(make_session_factory(engine)).export(seen.spans) is SpanExportResult.FAILURE
