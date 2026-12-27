"""The queue in Redis, by Arq. It holds only names of work; what the work is, and whether it is done, says Postgres."""

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from functools import partial
from typing import Any

from anyio.from_thread import BlockingPortal, start_blocking_portal
from arq.connections import ArqRedis
from pydantic import RedisDsn
from redis.asyncio.retry import Retry
from redis.backoff import ExponentialBackoff
from redis.exceptions import ConnectionError as NoConnection
from redis.exceptions import RedisError
from redis.exceptions import TimeoutError as NoAnswer

log = logging.getLogger(__name__)

ADVANCE, RENDER, COMPENSATE = "advance_run", "render_scene", "compensate"


def connect(url: RedisDsn, tries: int = 1) -> ArqRedis:
    """Nothing is asked yet, so this works while Redis is away. Work is kept as JSON: with pickle, which Arq would
    choose, whoever can write to Redis could run code in the worker."""
    redis: ArqRedis = ArqRedis.from_url(
        str(url),
        socket_connect_timeout=5,
        socket_timeout=10,
        health_check_interval=30,
        retry=Retry(ExponentialBackoff(cap=1, base=0.2), tries - 1),
        retry_on_error=[NoConnection, NoAnswer],
    )
    redis.job_serializer = _dump
    redis.job_deserializer = json.loads
    return redis


def _dump(job: dict[str, Any]) -> bytes:
    return json.dumps(job, default=str).encode()


class ArqRenderDispatcher:
    """Can be called from any thread. When Redis doesn't answer it says so in the log and goes on, because what is to
    be done is in Postgres already, and the recovery finds it there."""

    def __init__(self, portal: BlockingPortal, redis: ArqRedis) -> None:
        self._portal = portal
        self._redis = redis

    def advance_run(self, run_id: str, *, follow_up: bool = True) -> None:
        if not self._put(ADVANCE, run_id, name=f"advance:{run_id}") and follow_up:
            self._put(ADVANCE, run_id, name=f"advance:{run_id}:next")

    def render_scene(self, job_id: str, attempt: int = 1, delay_seconds: float = 0) -> None:
        self._put(RENDER, job_id, attempt, name=f"render:{job_id}:{attempt}", delay_seconds=delay_seconds)

    def compensate(self, task_id: str) -> None:
        self._put(COMPENSATE, task_id, name=f"compensate:{task_id}")

    def check(self) -> None:
        """Raises when Redis doesn't answer."""
        self._portal.call(self._ping)

    async def _ping(self) -> None:
        await self._redis.ping()

    def _put(self, work: str, *arguments: str | int, name: str, delay_seconds: float = 0) -> bool:
        """Whether it is in the queue now. False: something of this name is waiting there, or under way."""
        delay = timedelta(seconds=delay_seconds)
        try:
            job = self._portal.call(partial(self._redis.enqueue_job, work, *arguments, _job_id=name, _defer_by=delay))
        except (RedisError, OSError) as error:
            log.warning("the queue doesn't answer (%s): %s waits for the recovery", type(error).__name__, name)
            return True
        return job is not None


@contextmanager
def open_queue(url: RedisDsn) -> Iterator[ArqRenderDispatcher]:
    """Its connection lives in a thread with an event loop of its own, so plain functions can use it."""
    with start_blocking_portal(name="queue") as portal:
        redis = connect(url)
        try:
            yield ArqRenderDispatcher(portal, redis)
        finally:
            portal.call(redis.aclose)
