"""Spans on their way out, over a real connection."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from studio.settings import Settings
from studio.telemetry.run_context import in_run
from studio.telemetry.setup import make_exporters, open_tracing
from tests.builders import RUN_ID


@contextmanager
def collector() -> Iterator[tuple[str, list[tuple[str, bytes]]]]:
    got: list[tuple[str, bytes]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            got.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None: ...

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        yield f"http://127.0.0.1:{server.server_port}/v1/traces", got
        server.shutdown()
        thread.join()


def settings(address: str | None) -> Settings:
    return Settings(database_url="sqlite://", otlp_endpoint=address)


def test_spans_go_to_the_collector_before_the_studio_closes() -> None:
    with collector() as (address, got):
        with (
            open_tracing(make_exporters(settings(address))) as tracing,
            in_run(RUN_ID),
            tracing.get_tracer("test").start_as_current_span("write-a-script"),
        ):
            pass
        ((path, body),) = got
    assert path == "/v1/traces"
    assert b"write-a-script" in body
    assert bytes.fromhex(RUN_ID) in body


def test_without_an_address_nothing_leaves() -> None:
    assert make_exporters(settings(None)) == []


def test_a_collector_that_is_away_holds_nobody_up(caplog: pytest.LogCaptureFixture) -> None:
    began = time.monotonic()
    with (
        open_tracing(make_exporters(settings("http://127.0.0.1:9/v1/traces"))) as tracing,
        in_run(RUN_ID),
        tracing.get_tracer("test").start_as_current_span("step"),
    ):
        pass
    assert time.monotonic() - began < 5
    assert "Failed to export" in caplog.text
