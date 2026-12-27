"""The command itself, as a process that is started and stopped."""

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx2

from studio.domain import RunStatus
from studio.settings import Settings
from studio.store import make_engine, make_session_factory
from studio.store.run_store import RunStore


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


def wait_until_ready(client: httpx2.Client, path: str = "/readyz") -> None:
    for _ in range(200):
        try:
            if client.get(path).status_code == 200:
                return
        except httpx2.TransportError:
            time.sleep(0.1)
    raise AssertionError("it didn't start")


def test_a_studio_that_is_told_to_stop_finishes_what_it_was_asked(tmp_path: Path) -> None:
    address, port = f"sqlite:///{tmp_path / 'studio.db'}", free_port()
    environ = os.environ | {"STUDIO_DATABASE_URL": address, "STUDIO_API_PORT": str(port)}
    with (
        subprocess.Popen([sys.executable, "-m", "studio.api"], env=environ) as studio,
        httpx2.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client,
    ):
        try:
            wait_until_ready(client)
            form = {"brief": "Snails", "script_profile": "mock", "video_profile": "mock"}
            files = [("files", (f"{number}.md", b"A snail crosses the road. " * 4000)) for number in range(5)]
            run_id = client.post("/api/runs", data=form, files=files).json()["id"]
            studio.send_signal(signal.SIGTERM)
            assert studio.wait(timeout=20) == 0
        finally:
            studio.kill()
    engine = make_engine(Settings(database_url=address))
    assert RunStore(make_session_factory(engine)).get_run(run_id).status is RunStatus.AWAITING_APPROVAL
    engine.dispose()
