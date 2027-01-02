"""Who gets in, and what a cluster asks."""

import re
from collections.abc import Iterator

import pytest
from fastapi.routing import APIRoute

from studio.api.app import _studio_routes
from tests.api.conftest import Desk, OpenStudio
from tests.api.test_runs import refusal

TOKEN = "secret"  # noqa: S105


@pytest.mark.parametrize("header", [None, "Bearer wrong", "Bearer ", "Basic c2VjcmV0", "secret"])
def test_every_route_of_the_studio_asks_for_the_token(open_studio: OpenStudio, header: str | None) -> None:
    desk = open_studio(api_token=TOKEN)
    client = desk.client
    served = [route for route in _studio_routes(desk.container).routes if isinstance(route, APIRoute)]
    routes = [
        (path, method) for path, methods in client.get("/openapi.json").json()["paths"].items() for method in methods
    ]
    studio = [(path, method) for path, method in routes if path.startswith("/api")]
    assert studio
    assert set(studio) == {(route.path, method.lower()) for route in served for method in route.methods or ()}
    for path, method in studio:
        answer = client.request(
            method, re.sub(r"{\w+}", "1", path), headers={"Authorization": header} if header else {}
        )
        assert refusal(answer) == (401, "unauthorized", None), path
    assert {path for path, _ in routes} - {path for path, _ in studio} == {"/healthz", "/readyz"}


def test_a_stranger_is_refused_before_the_request_is_read(open_studio: OpenStudio) -> None:
    client = open_studio(api_token=TOKEN).client

    def body() -> Iterator[bytes]:
        raise AssertionError("somebody read the request")
        yield b""

    answer = client.post("/api/runs", content=body(), headers={"Content-Type": "multipart/form-data; boundary=x"})
    assert refusal(answer) == (401, "unauthorized", None)
    assert answer.headers["www-authenticate"] == "Bearer"


def test_the_token_opens_the_door(open_studio: OpenStudio) -> None:
    desk = open_studio(api_token=TOKEN)
    assert desk.client.get("/api/runs", headers={"Authorization": "Bearer secret"}).status_code == 200
    assert desk.client.get("/healthz").json() == {"status": "ok"}


@pytest.mark.parametrize("sender", ["cross-site", "same-site"])
def test_another_website_can_not_use_the_studio(desk: Desk, sender: str) -> None:
    """A browser sends a form with files anywhere, without asking first."""
    answer = desk.start(auto_approve_script=True, headers={"Sec-Fetch-Site": sender})
    assert refusal(answer) == (403, "other_website", None)
    assert desk.client.get("/api/runs").json()["runs"] == []


def test_another_website_does_not_learn_whether_there_is_a_token(open_studio: OpenStudio) -> None:
    client = open_studio(api_token=TOKEN).client
    assert refusal(client.get("/api/runs", headers={"Sec-Fetch-Site": "cross-site"})) == (403, "other_website", None)


@pytest.mark.parametrize("sender", ["same-origin", "none"])
def test_the_studios_own_page_can(desk: Desk, sender: str) -> None:
    assert desk.client.get("/api/runs", headers={"Sec-Fetch-Site": sender}).status_code == 200


def test_a_studio_that_can_not_work_says_so(desk: Desk) -> None:
    assert desk.client.get("/readyz").json() == {"status": "ok"}
    desk.container.checks["database"] = _fail  # type: ignore[index]
    answer = desk.client.get("/readyz")
    assert refusal(answer) == (503, "not_ready", None)
    assert answer.json()["message"] == "the database doesn't answer"
    assert desk.client.get("/healthz").status_code == 200


def _fail() -> None:
    raise ConnectionError("postgres://studio:hunter2@db")


STRANGERS = ["evil.test", "", "localhost.evil", "10.0.0.7:8000", "evil.test:80@localhost", "x" * 200]


@pytest.mark.parametrize("host", STRANGERS)
def test_foreign_empty_and_lookalike_hosts_are_refused(desk: Desk, host: str, caplog: pytest.LogCaptureFixture) -> None:
    """A website can point its own name at this computer. For the browser it is then the same site."""
    answer = desk.start(auto_approve_script=True, headers={"Host": host, "Sec-Fetch-Site": "same-origin"})
    assert refusal(answer) == (421, "unknown_host", None)
    told = [record.getMessage() for record in caplog.records if record.name == "studio.api.access"]
    assert told == [f"unknown host {host[:100]!r}"]
    assert desk.client.get("/api/runs").json()["runs"] == []


@pytest.mark.parametrize("host", STRANGERS)
def test_health_open_to_any_host(desk: Desk, host: str) -> None:
    for path in ("/healthz", "/readyz"):
        answer = desk.client.get(path, headers={"Host": host})
        assert (answer.status_code, answer.json()) == (200, {"status": "ok"})


@pytest.mark.parametrize("host", ["LOCALHOST", "localhost:8000", "localhost.", "[::1]", "[::1]:8000", "127.0.0.1:80"])
def test_configured_host_forms_are_not_refused(desk: Desk, host: str) -> None:
    assert desk.client.get("/api/models", headers={"Host": host}).status_code == 200


def test_a_configured_name_may_end_with_a_dot(open_studio: OpenStudio) -> None:
    client = open_studio(allowed_hosts="studio.example.com.").client
    for host in ("studio.example.com", "studio.example.com."):
        assert client.get("/api/models", headers={"Host": host}).status_code == 200


def test_only_the_names_that_are_configured_are_known(open_studio: OpenStudio) -> None:
    client = open_studio(allowed_hosts="Studio.example.com").client
    assert client.get("/api/models", headers={"Host": "studio.example.com"}).status_code == 200
    assert refusal(client.get("/api/models")) == (421, "unknown_host", None)


def test_a_request_with_two_hosts_is_refused(desk: Desk) -> None:
    hosts = [("Host", "localhost"), ("Host", "evil.test")]
    assert refusal(desk.client.get("/api/models", headers=hosts)) == (421, "unknown_host", None)
