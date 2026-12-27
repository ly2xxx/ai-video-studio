"""A video provider outside the studio. It speaks as LiteLLM's proxy does, over real HTTP, and keeps its own ledger:
whatever the studio believes, this is what would be paid."""

import json
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import NamedTuple

from imageio_ffmpeg import get_ffmpeg_exe


class Order(NamedTuple):
    key: str
    prompt: str
    seconds: int


class FilmHouse:
    """What a prompt says decides how it goes: `[busy]` is sent away once, the answer to `[lost]` gets lost once,
    and `[blocked]` is never filmed."""

    def __init__(self) -> None:
        self.asked: list[Order] = []
        self.ledger: dict[str, Order] = {}
        """The orders it took, by their keys. Each is paid once."""
        self.address = ""

    def take(self, order: Order) -> tuple[HTTPStatus, object]:
        first = order.key not in {asked.key for asked in self.asked}
        self.asked.append(order)
        if first and "[busy]" in order.prompt:
            return HTTPStatus.TOO_MANY_REQUESTS, {"error": {"message": "too many orders"}}
        self.ledger.setdefault(order.key, order)
        if first and "[lost]" in order.prompt:
            return HTTPStatus.GATEWAY_TIMEOUT, {"error": {"message": "no answer in time"}}
        return HTTPStatus.OK, {"id": order.key, "status": "queued"}

    def look(self, key: str) -> tuple[HTTPStatus, object]:
        if "[blocked]" in self.ledger[key].prompt:
            error = {"code": "content_policy_violation", "message": "this can't be filmed"}
            return HTTPStatus.OK, {"id": key, "status": "failed", "error": error}
        return HTTPStatus.OK, {"id": key, "status": "completed"}


@contextmanager
def open_film_house() -> Iterator[FilmHouse]:
    house = FilmHouse()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            order = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            taken = Order(self.headers["Idempotency-Key"], order["prompt"], int(order["seconds"]))
            status, answer = house.take(taken)
            self._answer(status, json.dumps(answer).encode())

        def do_GET(self) -> None:
            _, _, _, key, *content = self.path.split("/")
            if content:
                self._answer(HTTPStatus.OK, _clip(house.ledger[key].seconds))
                return
            status, answer = house.look(key)
            self._answer(status, json.dumps(answer).encode())

        def _answer(self, status: HTTPStatus, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            """The tests look at the ledger."""

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        house.address = f"http://127.0.0.1:{server.server_port}/v1"
        try:
            yield house
        finally:
            server.shutdown()
            thread.join()


@cache
def _clip(seconds: int) -> bytes:
    picture = ("-f", "lavfi", "-i", f"color=teal:s=160x90:r=12:d={seconds}")
    command = [get_ffmpeg_exe(), *picture, "-f", "mp4", "-movflags", "frag_keyframe+empty_moov", "-"]
    return subprocess.run(command, capture_output=True, check=True).stdout  # noqa: S603  # our own command
