"""The queue for tests and for a studio without Redis: it is in memory, and gone when the process ends."""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from queue import Empty, SimpleQueue
from threading import Thread
from time import sleep

type Work = Callable[[], None]

log = logging.getLogger(__name__)

PAUSES = (1.0, 5.0)
"""Seconds before the second try, and before the third. A database that is busy or starts again needs no more."""


class InlineDispatcher:
    """Puts work aside until `drain` or the thread of `working` does it. Never in the request that asked for it."""

    def __init__(self) -> None:
        self._queue: SimpleQueue[Work | None] = SimpleQueue()
        self._advance: Callable[[str], None] | None = None

    def connect(self, advance: Callable[[str], None]) -> None:
        """Say who does the work. It comes later, because whoever does it needs the dispatcher, too."""
        self._advance = advance

    def advance_run(self, run_id: str, *, follow_up: bool = True) -> None:  # noqa: ARG002
        self._queue.put(lambda: self._connected()(run_id))

    def render_scene(self, job_id: str, attempt: int = 1, delay_seconds: float = 0) -> None:
        log.warning("nobody renders yet: job %s, attempt %s, after %s s", job_id, attempt, delay_seconds)

    def compensate(self, task_id: str) -> None:
        log.warning("nobody tidies up yet: task %s", task_id)

    def drain(self) -> None:
        """Do all there is, and what comes of it. For tests: what goes wrong is raised."""
        while True:
            try:
                work = self._queue.get_nowait()
            except Empty:
                return
            if work is not None:
                work()

    @contextmanager
    def working(self) -> Iterator[None]:
        """Do the work in a thread of its own as it comes. The work that is under way at the end is finished."""
        thread = Thread(target=self._work, name="inline-worker")
        thread.start()
        try:
            yield
        finally:
            self._queue.put(None)
            thread.join()

    def _work(self) -> None:
        while (work := self._queue.get()) is not None:
            self._try(work)

    def _try(self, work: Work) -> None:
        """All work can be done again: each step first looks at what is saved."""
        for pause in (*PAUSES, None):
            try:
                work()
            except Exception:
                log.exception("a piece of work failed")
            else:
                return
            if pause is not None:
                sleep(pause)

    def _connected(self) -> Callable[[str], None]:
        if self._advance is None:
            raise RuntimeError("connect() was not called")
        return self._advance
