"""Where spans go. Nothing is global: who wants to trace is given a tracer."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter

from studio.settings import Settings
from studio.telemetry.run_context import RunAttributes

EXPORT_SECONDS = 3
"""With every try together. A worker that has to stop waits for the last spans, and needs its time for the clips."""


def make_exporters(settings: Settings) -> list[SpanExporter]:
    if settings.otlp_endpoint is None:
        return []
    return [OTLPSpanExporter(endpoint=str(settings.otlp_endpoint), timeout=EXPORT_SECONDS)]


@contextmanager
def open_tracing(exporters: Iterable[SpanExporter]) -> Iterator[TracerProvider]:
    """Spans leave in a thread of their own, a second after they end. One that can't leave is logged and forgotten."""
    provider = TracerProvider(resource=Resource({SERVICE_NAME: "ai-video-studio"}), shutdown_on_exit=False)
    provider.add_span_processor(RunAttributes())
    for exporter in exporters:
        provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=1000))
    try:
        yield provider
    finally:
        provider.shutdown()
