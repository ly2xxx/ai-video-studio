from opentelemetry.trace import format_trace_id

from studio.telemetry.run_context import in_run, root_id
from tests.builders import RUN_ID
from tests.telemetry.spans import Recorder

OTHER = "f" * 32


def test_the_trace_of_a_run_has_its_id() -> None:
    seen = Recorder()
    for _ in range(2):  # two processes, two days
        with in_run(RUN_ID), seen.tracer.start_as_current_span("step"):
            pass
    for span in seen.spans:
        assert format_trace_id(span.context.trace_id) == RUN_ID
        assert span.parent is not None
        assert span.parent.span_id == root_id(RUN_ID)


def test_a_call_inside_a_step_hangs_from_the_step() -> None:
    seen = Recorder()
    with (
        in_run(RUN_ID),
        seen.tracer.start_as_current_span("step"),
        in_run(RUN_ID, {"scene": "s01"}),
        seen.tracer.start_as_current_span("call"),
    ):
        pass
    call, step = seen.spans
    assert call.parent is not None
    assert call.parent.span_id == step.context.span_id
    assert call.attributes == {"scene": "s01"}
    assert step.attributes == {}


def test_work_for_another_run_is_in_the_trace_of_that_run() -> None:
    seen = Recorder()
    with (
        in_run(RUN_ID, {"scene": "s01"}),
        seen.tracer.start_as_current_span("step"),
        in_run(OTHER),
        seen.tracer.start_as_current_span("call"),
    ):
        pass
    call, _ = seen.spans
    assert format_trace_id(call.context.trace_id) == OTHER
    assert call.attributes == {}
