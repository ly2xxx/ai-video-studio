"""The studio's API over a database file, with the offline models."""

from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from imageio_ffmpeg import get_ffmpeg_exe

from studio.api.app import create_app
from studio.container import Container, open_container
from studio.settings import Settings
from studio.worker import render_service
from studio.worker.inline import InlineDispatcher
from studio.worker.local import connected

type OpenStudio = Callable[..., "Desk"]


class Desk:
    """One copy of the API, and the work it has queued."""

    def __init__(self, container: Container, dispatcher: InlineDispatcher) -> None:
        self.container = container
        self.dispatcher = dispatcher
        self.client = TestClient(create_app(container), base_url="http://localhost", raise_server_exceptions=False)

    def start(self, files: Any = None, headers: Any = None, **fields: Any) -> Any:
        """Ask for a run. The answer comes before any work is done."""
        form = {"brief": "How does a snail cross the road?", "script_profile": "mock", "video_profile": "mock"} | fields
        sources = files or [("files", ("snails.md", b"A snail crosses the road slowly."))]
        return self.client.post("/api/runs", data=form, files=sources, headers=headers)

    def waiting_run(self) -> str:
        """The id of a run whose script waits for a person."""
        run_id: str = self.start().json()["id"]
        self.dispatcher.drain()
        return run_id

    def review(self, run_id: str, action: str, **fields: Any) -> Any:
        command = {"action": action, "script_version": 1} | fields
        return self.client.post(f"/api/runs/{run_id}/review", json=command, headers={"X-Studio-Actor": "mara"})


@pytest.fixture
def open_studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[OpenStudio]:
    """Opens as many copies as a test needs, all over one database."""
    monkeypatch.setattr(render_service, "POLL_SECONDS", 0)
    with ExitStack() as opened:

        def open_one(environ: Mapping[str, str] | None = None, **settings: Any) -> Desk:
            address, ffmpeg = f"sqlite:///{tmp_path / 'studio.db'}", get_ffmpeg_exe()
            chosen, dispatcher = Settings(database_url=address, ffmpeg=ffmpeg, **settings), InlineDispatcher()
            container = opened.enter_context(open_container(chosen, environ or {}, dispatcher))
            opened.enter_context(connected(container, dispatcher))
            return Desk(container, dispatcher)

        yield open_one


@pytest.fixture
def desk(open_studio: OpenStudio) -> Desk:
    return open_studio()
