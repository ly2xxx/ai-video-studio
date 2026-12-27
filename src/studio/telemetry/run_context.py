"""One trace for each run: the run's id is the trace's id, whichever process works on it, and on whatever day."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from opentelemetry import context, trace
from opentelemetry.sdk.trace import Span, SpanProcessor
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags
from opentelemetry.util.types import AttributeValue

ATTRIBUTES = context.create_key("studio-attributes")


def root_id(run_id: str) -> int:
    """The span that all others of a run hang from. Nobody ever ends it, so it isn't among them."""
    return int(run_id[:16], 16) or 1


@contextmanager
def in_run(run_id: str, attributes: Mapping[str, AttributeValue] | None = None) -> Iterator[None]:
    """Spans that start in here belong to the run, and have these attributes. Inside one of its steps they hang from
    that step."""
    here = context.get_current()
    if trace.get_current_span().get_span_context().trace_id != int(run_id, 16):
        flags = TraceFlags(TraceFlags.SAMPLED)
        root = SpanContext(int(run_id, 16), root_id(run_id), is_remote=True, trace_flags=flags)
        here = trace.set_span_in_context(NonRecordingSpan(root))
    token = context.attach(context.set_value(ATTRIBUTES, attributes or {}, here))
    try:
        yield
    finally:
        context.detach(token)


class RunAttributes(SpanProcessor):
    """Gives each new span the attributes of `in_run`."""

    def on_start(self, span: Span, parent_context: context.Context | None = None) -> None:
        attributes = context.get_value(ATTRIBUTES, parent_context)
        if isinstance(attributes, Mapping):
            span.set_attributes(attributes)
