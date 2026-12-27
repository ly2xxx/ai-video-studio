"""Keeps the spans in the studio's own database, so that a run's trace can be seen with no other server."""

import logging
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Literal

from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from opentelemetry.trace import StatusCode, format_span_id, format_trace_id
from pydantic import JsonValue
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from studio.domain import DomainModel, Text, UtcTime
from studio.store.tables import RunSpanRow
from studio.telemetry.run_context import root_id

log = logging.getLogger(__name__)


class SpanView(DomainModel):
    id: Text
    parent_id: Text | None
    """None for a step of the run itself."""
    name: Text
    started_at: UtcTime
    duration_ms: float
    status: Literal["ok", "error"]
    attributes: Mapping[str, JsonValue]


class RunTrace(DomainModel):
    run_id: Text
    spans: tuple[SpanView, ...]
    """The earliest first."""


class RunSpans(SpanExporter):
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        try:
            with self._sessions.begin() as session:
                session.add_all(_row(span) for span in spans)
        except SQLAlchemyError as error:
            log.warning("%d spans are lost: %s", len(spans), type(error).__name__)
            return SpanExportResult.FAILURE
        return SpanExportResult.SUCCESS

    def trace(self, run_id: str) -> RunTrace:
        query = (
            select(RunSpanRow.body).where(RunSpanRow.run_id == run_id).order_by(RunSpanRow.started_at, RunSpanRow.id)
        )
        with self._sessions() as session:
            spans = tuple(SpanView.model_validate(body) for body in session.scalars(query))
        return RunTrace(run_id=run_id, spans=spans)


def _row(span: ReadableSpan) -> RunSpanRow:
    run_id, began, ended = format_trace_id(span.context.trace_id), span.start_time or 0, span.end_time or 0
    is_step = span.parent is None or span.parent.span_id == root_id(run_id)
    view = SpanView(
        id=format_span_id(span.context.span_id),
        parent_id=None if is_step or span.parent is None else format_span_id(span.parent.span_id),
        name=span.name,
        started_at=datetime.fromtimestamp(began / 1e9, UTC),
        duration_ms=round((ended - began) / 1e6, 3),
        status="error" if span.status.status_code is StatusCode.ERROR else "ok",
        attributes={key: _plain(value) for key, value in (span.attributes or {}).items()},
    )
    return RunSpanRow(run_id=run_id, id=view.id, started_at=view.started_at, body=view.model_dump(mode="json"))


def _plain(value: object) -> JsonValue:
    return list(value) if isinstance(value, tuple) else value  # type: ignore[return-value]  # OpenTelemetry has no others
