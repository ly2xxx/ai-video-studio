"""The studio is ready only when its files can be stored."""

import pytest

from studio.artifacts import ArtifactStoreUnavailable, InMemoryArtifactStore
from tests.api.conftest import Desk, OpenStudio
from tests.api.test_runs import refusal


def test_it_is_ready_when_the_storage_answers(desk: Desk) -> None:
    assert "artifact store" in desk.container.checks
    assert desk.client.get("/readyz").status_code == 200


def test_it_is_not_ready_while_the_storage_is_out(open_studio: OpenStudio, monkeypatch: pytest.MonkeyPatch) -> None:
    def down(_: object) -> None:
        raise ArtifactStoreUnavailable("can't find the bucket 'studio': 404")

    monkeypatch.setattr(InMemoryArtifactStore, "check", down)
    answer = open_studio().client.get("/readyz")
    assert refusal(answer) == (503, "not_ready", None)
    assert answer.json()["message"] == "the artifact store doesn't answer"


def test_it_does_not_ask_redis(desk: Desk) -> None:
    """Without the queue an order is still taken, and the worker finds it in the database later."""
    assert set(desk.container.checks) == {"database", "artifact store"}
