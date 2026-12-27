"""The worker: Arq takes work from the queue, and the services do it."""

import asyncio
import logging
from collections.abc import Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from typing import TYPE_CHECKING, Any, cast

from arq import Retry, cron
from arq.worker import Function, Worker, func
from redis.exceptions import RedisError

from studio.container import Container
from studio.worker.arq_dispatcher import ADVANCE, COMPENSATE, RENDER, ArqRenderDispatcher, connect
from studio.worker.health import Pulse, health_server
from studio.worker.recovery import recover_stalled_work
from studio.worker.rendering import open_render_service

if TYPE_CHECKING:
    from arq.typing import WorkerCoroutine

log = logging.getLogger(__name__)

WORK_AT_ONCE = 10
REDIS_TRIES = 4
REDIS_PAUSE_SECONDS = 1.0
LONGEST_WORK_SECONDS = 600
"""When a worker is killed without a warning, its work waits this long before another one may take it."""
TRIES = 1_000_000  # Arq counts every step of a render as one. What may be tried again, the studio counts itself.


async def work(container: Container, queue: ArqRenderDispatcher) -> None:
    """Until SIGTERM. Then it takes nothing new, finishes what it can in the time it has, and leaves the rest."""
    if container.settings.redis_url is None:
        raise ValueError("a worker needs a queue")
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(3 * WORK_AT_ONCE, thread_name_prefix="work"))
    pulse = Pulse()
    checks = {**container.checks, "queue": queue.check}
    async with open_render_service(container) as service:

        async def advance_run(_: dict[str, Any], run_id: str) -> None:
            await asyncio.to_thread(container.runner.advance, run_id)

        async def render_scene(_: dict[str, Any], job_id: str, attempt: int) -> None:
            seconds = await service.render_scene(job_id, attempt)
            if seconds is not None:
                raise Retry(defer=seconds)  # the place in the queue is free while the provider works

        async def compensate(_: dict[str, Any], task_id: str) -> None:
            await asyncio.to_thread(container.compensator.carry_out, task_id)

        async def recover(_: dict[str, Any]) -> None:
            await asyncio.to_thread(recover_stalled_work, container.store, container.dispatcher)

        worker = _Worker(
            functions=[_work(ADVANCE, advance_run), _work(RENDER, render_scene), _work(COMPENSATE, compensate)],
            cron_jobs=[
                cron(cast("WorkerCoroutine", recover), name="recover_stalled_work", second=0, run_at_startup=True)
            ],
            redis_pool=(redis := connect(container.settings.redis_url, REDIS_TRIES)),
            job_serializer=redis.job_serializer,
            job_deserializer=redis.job_deserializer,
            max_jobs=WORK_AT_ONCE,
            job_timeout=LONGEST_WORK_SECONDS,
            job_completion_wait=container.settings.worker_grace_seconds,
            max_tries=TRIES,
            keep_result=0,  # Arq takes no work of a name whose result it still has
        )
        beat = asyncio.create_task(pulse.beat())
        try:
            port = container.settings.worker_health_port
            with health_server(pulse, checks, lambda: not worker.allow_pick_jobs, port):
                await _run(worker)
        finally:
            beat.cancel()
            # A thread can't be cancelled, and a script may take minutes. Its run is in the queue again already, so
            # nobody waits for the thread: the loop closes an empty pool in place of the one that is still busy.
            asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(1))


class _Worker(Worker):
    async def start_jobs(self, job_ids: list[bytes]) -> None:
        for job_id in job_ids:
            try:
                await super().start_jobs([job_id])
            except RedisError:
                self._release_sem_dec_counter_on_complete()  # Arq took a place for it, and wouldn't give it back
                raise


async def _run(worker: Worker) -> None:
    """Redis may go away and come back. What is under way goes on meanwhile."""
    try:
        while worker.allow_pick_jobs:
            try:
                await worker.async_run()
            except (RedisError, OSError) as error:
                log.warning("the queue doesn't answer (%s); trying again", type(error).__name__)
                await asyncio.sleep(REDIS_PAUSE_SECONDS)
    except asyncio.CancelledError:
        if worker.allow_pick_jobs:
            raise  # this isn't how Arq stops after a signal
        log.info("stopped; what isn't finished is in the queue again")
    finally:
        with suppress(RedisError, OSError):
            await worker.close()


def _work(name: str, coroutine: Callable[..., Coroutine[Any, Any, None]]) -> Function:
    return func(cast("WorkerCoroutine", coroutine), name=name)
