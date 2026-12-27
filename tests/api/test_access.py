"""Who gets in, and what a cluster asks."""

import re
from collections.abc import Iterator

import pytest

from tests.api.conftest import Desk, OpenStudio
from tests.api.test_runs import refusal

TOKEN = "secret"  # noqa: S105


@pytest.mark.parametrize("header", [None, "Bearer wrong", "Bearer ", "Basic c2VjcmV0", "secret"])
def test_every_route_of_the_studio_asks_for_the_token(open_studio: OpenStudio, header: str | None) -> None:
    client = open_studio(api_token=TOKEN).client
    routes = [
        (path, method) for path, methods in client.get("/openapi.json").json()["paths"].items() for method in methods
    ]
    studio = [(path, method) for path, method in routes if path.startswith("/api")]
    assert len(studio) == 12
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
