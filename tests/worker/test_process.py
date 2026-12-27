"""The worker for real: Postgres, Redis, and an S3 inside this process."""

import asyncio
import os
import signal
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from threading import Event
from typing import TYPE_CHECKING

import httpx2
import pytest
from arq.worker import Worker
from imageio_ffmpeg import get_ffmpeg_exe
from pydantic import RedisDsn
from redis import Redis
from redis.exceptions import ConnectionError as NoConnection
from redis.exceptions import RedisError

from studio.artifacts import clip_key, film_key
from studio.container import Container, open_container
from studio.domain import JobStatus, RunStatus
from studio.graph.checkpointer import make_checkpoint_tables
from studio.graph.service import NewRun, SourceFile
from studio.settings import Settings
from studio.store import Base, make_engine
from studio.store.run_store import Step
from studio.worker import process, render_service
from studio.worker.arq_dispatcher import ArqRenderDispatcher, open_queue
from studio.worker.process import work
from studio.worker.recovery import recover_stalled_work
from tests.api.test_main import free_port, wait_until_ready
from tests.artifacts.conftest import BUCKET, s3
from tests.builders import make_video_model

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

__all__ = ["s3"]

pytestmark = [pytest.mark.postgres, pytest.mark.redis]


@pytest.fixture
def redis_url() -> Iterator[str]:
    """An empty database of a Redis that is there for tests."""
    address = os.environ.get("STUDIO_TEST_REDIS_URL")
    if not address:
        pytest.skip("STUDIO_TEST_REDIS_URL is not set")
    with Redis.from_url(address) as redis:
        assert redis.dbsize() == 0, "this Redis isn't empty, so it isn't there for tests"
        yield address
        redis.flushdb()


class Plant:
    """An API and a worker over one database and one queue."""

    def __init__(self, container: Container, queue: ArqRenderDispatcher) -> None:
        self.container, self.queue = container, queue

    def start(self, brief: str = "How does a snail cross the road?") -> str:
        request = NewRun(
            brief=brief,
            script_model="mock",
            video_model=make_video_model(resolution="160x90"),
            auto_approve_script=True,
        )
        return self.container.service.start(
            request, [SourceFile(name="a.md", data=b"A snail crosses the road.")], "mara"
        ).id

    def work_until(self, enough: Callable[[], bool]) -> None:
        """A worker of its own, told to stop as Kubernetes does it."""

        async def watch() -> None:
            worker = asyncio.create_task(work(self.container, self.queue))
            async with asyncio.timeout(30):
                while not worker.done() and not await asyncio.to_thread(enough):
                    await asyncio.sleep(0.05)
            os.kill(os.getpid(), signal.SIGTERM)
            await worker

        asyncio.run(watch())

    def statuses(self, run_id: str) -> set[JobStatus]:
        return {job.status for job in self.container.store.list_jobs(run_id)}

    def is_complete(self, run_id: str) -> bool:
        return self.container.store.get_run(run_id).status is RunStatus.COMPLETED


@pytest.fixture
def plant(postgres_url: str, redis_url: str, s3: "S3Client", monkeypatch: pytest.MonkeyPatch) -> Iterator[Plant]:  # noqa: ARG001
    monkeypatch.setattr(render_service, "POLL_SECONDS", 0.1)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    settings = Settings(
        database_url=postgres_url,
        redis_url=RedisDsn(redis_url),
        s3_bucket=BUCKET,
        s3_region="us-east-1",
        ffmpeg=get_ffmpeg_exe(),
        worker_health_port=0,
        worker_grace_seconds=5,
    )
    engine = make_engine(settings)
    Base.metadata.create_all(engine)
    engine.dispose()
    make_checkpoint_tables(settings)
    with ExitStack() as opened:
        queue = opened.enter_context(open_queue(RedisDsn(redis_url)))
        yield Plant(opened.enter_context(open_container(settings, {}, queue)), queue)


def test_a_run_goes_from_the_api_to_its_film(plant: Plant) -> None:
    run_id = plant.start()
    plant.work_until(lambda: plant.is_complete(run_id))
    jobs, store = plant.container.store.list_jobs(run_id), plant.container.artifacts
    assert len(jobs) == 3
    assert all(store.exists(clip_key(run_id, job.idempotency_key)) for job in jobs)
    assert b"moov" in store.get(film_key(run_id, 1))


def test_what_two_workers_did_is_one_trace(plant: Plant) -> None:
    run_id = plant.start()
    plant.work_until(lambda: JobStatus.SUBMITTED in plant.statuses(run_id))
    plant.work_until(lambda: plant.is_complete(run_id))
    plant.container.tracing.force_flush()
    names = Counter(span.name for span in plant.container.traces.trace(run_id).spans)
    assert (names["script.write"], names["video.submit"], names["assemble_film"]) == (1, 3, 1)


def test_what_a_cancelled_run_left_is_tidied_up(plant: Plant) -> None:
    store, step = plant.container.store, Step(actor="test", node="test", event="test")
    run_id = plant.start()
    for status in (RunStatus.DRAFTING, RunStatus.RENDERING, RunStatus.ASSEMBLING):
        store.transition(run_id, status, step, script_version=1)
    plant.container.artifacts.put(film_key(run_id, 1), b"half a film", "video/mp4")
    plant.container.service.cancel(run_id, "mara")
    plant.work_until(lambda: not store.list_pending_compensations())
    assert not plant.container.artifacts.exists(film_key(run_id, 1))


def test_a_second_worker_goes_on_where_the_first_was_stopped(plant: Plant) -> None:
    run_id = plant.start()
    plant.work_until(lambda: JobStatus.SUBMITTED in plant.statuses(run_id))
    plant.work_until(lambda: plant.is_complete(run_id))
    events = [event.event for event in plant.container.store.list_events(run_id)]
    assert events.count("render_submitted") == events.count("render_succeeded") == 3


def test_losing_the_queue_loses_no_work(plant: Plant, redis_url: str) -> None:
    run_id = plant.start()
    with Redis.from_url(redis_url) as redis:
        redis.flushdb()
    plant.work_until(lambda: plant.is_complete(run_id))


def test_a_decision_is_not_lost_while_the_run_is_worked_on(plant: Plant, redis_url: str) -> None:
    for _ in range(3):
        plant.queue.advance_run("r")
        plant.queue.render_scene("j", 1, delay_seconds=60)
    with Redis.from_url(redis_url) as redis:
        waiting = {name.decode(): score for name, score in redis.zrange("arq:queue", 0, -1, withscores=True)}
        assert b'"advance_run"' in redis.get("arq:job:advance:r")
    assert set(waiting) == {"advance:r", "advance:r:next", "render:j:1"}
    assert waiting["render:j:1"] - time.time() * 1000 == pytest.approx(60_000, abs=5_000)


def test_a_worker_outlives_a_redis_that_goes_away(plant: Plant, monkeypatch: pytest.MonkeyPatch) -> None:
    run_id, take = plant.start(), Worker.start_jobs
    failures = [NoConnection()] * 12

    async def start_jobs(self: Worker, job_ids: list[bytes]) -> None:
        if job_ids and failures:
            self.job_counter += 1  # as Arq does it, before it asks Redis
            await self.sem.acquire()
            raise failures.pop()
        await take(self, job_ids)

    monkeypatch.setattr(process, "REDIS_PAUSE_SECONDS", 0)
    monkeypatch.setattr(Worker, "start_jobs", start_jobs)
    plant.work_until(lambda: JobStatus.SUCCEEDED in plant.statuses(run_id))


def test_a_script_under_way_is_not_queued_again_by_the_recovery(plant: Plant, redis_url: str) -> None:
    run_id = plant.start()
    for _ in range(2):
        recover_stalled_work(plant.container.store, plant.queue)
    with Redis.from_url(redis_url) as redis:
        assert redis.zrange("arq:queue", 0, -1) == [f"advance:{run_id}".encode()]


def test_a_worker_does_not_wait_for_a_model_that_is_slow(plant: Plant, monkeypatch: pytest.MonkeyPatch) -> None:
    begun, over = Event(), Event()

    def advance(_: str) -> None:
        begun.set()
        over.wait(20)

    monkeypatch.setattr(plant.container.runner, "advance", advance)
    plant.start()
    start = time.monotonic()
    try:
        plant.work_until(begun.is_set)
        assert time.monotonic() - start < 15
    finally:
        over.set()


def test_the_command_starts_and_stops(postgres_url: str, redis_url: str) -> None:
    settings = {
        "STUDIO_DATABASE_URL": postgres_url,
        "STUDIO_REDIS_URL": redis_url,
        "STUDIO_S3_BUCKET": BUCKET,
        "STUDIO_S3_REGION": "us-east-1",
        "STUDIO_WORKER_HEALTH_PORT": str(port := free_port()),
    }
    make_checkpoint_tables(Settings(database_url=postgres_url))
    with (
        subprocess.Popen([sys.executable, "-m", "studio.worker"], env=os.environ | settings) as worker,
        httpx2.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client,
    ):
        try:
            wait_until_ready(client, "/healthz")
            worker.send_signal(signal.SIGTERM)
            assert worker.wait(timeout=20) == 0
        finally:
            worker.kill()


def test_the_api_answers_while_redis_is_away(caplog: pytest.LogCaptureFixture) -> None:
    with open_queue(RedisDsn("redis://127.0.0.1:1/0")) as queue:
        queue.advance_run("r")
        assert "advance:r waits for the recovery" in caplog.text
        with pytest.raises(RedisError):
            queue.check()
