"""The studio's API over a database file, with the offline models."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studio.api.app import create_app
from studio.container import Container, open_container
from studio.settings import Settings

type OpenStudio = Callable[..., "Desk"]


class Desk:
    """One copy of the API, and the work it has queued."""

    def __init__(self, container: Container) -> None:
        self.container = container
        self.client = TestClient(create_app(container), raise_server_exceptions=False)

    def start(self, files: Any = None, **fields: Any) -> Any:
        """Ask for a run. The answer comes before any work is done."""
        form = {"brief": "How does a snail cross the road?", "script_profile": "mock", "video_profile": "mock"} | fields
        sources = files or [("files", ("snails.md", b"A snail crosses the road slowly."))]
        return self.client.post("/api/runs", data=form, files=sources)

    def waiting_run(self) -> str:
        """The id of a run whose script waits for a person."""
        run_id: str = self.start().json()["id"]
        self.container.dispatcher.drain()
        return run_id

    def review(self, run_id: str, action: str, **fields: Any) -> Any:
        command = {"action": action, "script_version": 1} | fields
        return self.client.post(f"/api/runs/{run_id}/review", json=command, headers={"X-Studio-Actor": "mara"})


@pytest.fixture
def open_studio(tmp_path: Path) -> Iterator[OpenStudio]:
    """Opens as many copies as a test needs, all over one database."""
    with ExitStack() as opened:

        def open_one(**settings: Any) -> Desk:
            chosen = Settings(database_url=f"sqlite:///{tmp_path / 'studio.db'}", **settings)
            return Desk(opened.enter_context(open_container(chosen, {})))

        yield open_one


@pytest.fixture
def desk(open_studio: OpenStudio) -> Desk:
    return open_studio()
