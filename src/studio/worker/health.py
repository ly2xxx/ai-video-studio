"""Tells Kubernetes how the worker is. It has a thread of its own, so it answers even when the event loop hangs."""

import asyncio
import json
import logging
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

log = logging.getLogger(__name__)

LONGEST_TURN_SECONDS = 30.0


class Pulse:
    """Beats as long as the event loop turns."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._last = clock()

    async def beat(self) -> None:
        while True:
            self._last = self._clock()
            await asyncio.sleep(1)

    @property
    def is_alive(self) -> bool:
        return self._clock() - self._last < LONGEST_TURN_SECONDS


@contextmanager
def health_server(
    pulse: Pulse, checks: Mapping[str, Callable[[], None]], is_stopping: Callable[[], bool], port: int
) -> Iterator[int]:
    """`/healthz`: the loop turns. `/readyz`: and all it needs answers, and it isn't stopping. Gives the port."""

    def problem(path: str) -> str | None:
        if not pulse.is_alive:
            return "the event loop hangs"
        if path == "/healthz":
            return None
        if is_stopping():
            return "stopping"
        for name, check in checks.items():
            try:
                check()
            except Exception:
                log.exception("the %s doesn't answer", name)
                return f"the {name} doesn't answer"
        return None

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path not in {"/healthz", "/readyz"}:
                self._answer(HTTPStatus.NOT_FOUND, {"status": "there is only /healthz and /readyz"})
            elif told := problem(self.path):
                self._answer(HTTPStatus.SERVICE_UNAVAILABLE, {"status": told})
            else:
                self._answer(HTTPStatus.OK, {"status": "ok"})

        def _answer(self, status: HTTPStatus, body: dict[str, str]) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_: object) -> None:
            """A probe every few seconds is nothing to write down."""

    server = ThreadingHTTPServer(("", port), Handler)
    thread = Thread(target=server.serve_forever, name="health")
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
