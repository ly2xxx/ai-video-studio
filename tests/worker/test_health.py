import json
from collections.abc import Callable
from http.client import HTTPConnection

from studio.worker.health import LONGEST_TURN_SECONDS, Pulse, health_server


def ask(port: int, path: str) -> tuple[int, str]:
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", path)
        answer = connection.getresponse()
        return answer.status, json.loads(answer.read())["status"]
    finally:
        connection.close()


def test_it_tells_how_the_worker_is() -> None:
    now, stopping, broken = [0.0], [False], [False]

    def queue() -> None:
        if broken[0]:
            raise ConnectionError("redis://:hunter2@redis")

    checks: dict[str, Callable[[], None]] = {"queue": queue}
    with health_server(Pulse(lambda: now[0]), checks, lambda: stopping[0], port=0) as port:
        assert ask(port, "/healthz") == ask(port, "/readyz") == (200, "ok")
        broken[0] = True
        assert ask(port, "/readyz") == (503, "the queue doesn't answer")
        assert ask(port, "/healthz") == (200, "ok")
        broken[0], stopping[0] = False, True
        assert ask(port, "/readyz") == (503, "stopping")
        assert ask(port, "/healthz") == (200, "ok")  # or it would be killed while it finishes its work
        now[0] = LONGEST_TURN_SECONDS
        assert ask(port, "/healthz") == (503, "the event loop hangs")
        assert ask(port, "/metrics")[0] == 404
