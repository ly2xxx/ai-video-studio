"""The queue of a studio without Redis: it is in memory, and gone when the process ends."""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
from heapq import heappop, heappush
from itertools import count
from threading import Condition, Thread
from time import monotonic, sleep

log = logging.getLogger(__name__)

PAUSES = (1.0, 5.0)
"""Seconds before the second try, and before the third. A database that is busy or starts again needs no more."""
RECOVER_SECONDS = 60.0


@dataclass(frozen=True)
class Hands:
    """Who does the work. Each call returns when it is done."""

    advance: Callable[[str], None]
    render: Callable[[str, int], float | None]
    """One step of a scene. It says in how many seconds the next one is due."""
    compensate: Callable[[str], None]
    recover: Callable[[], object]
    """Queue what the database says there is to do."""


@dataclass(order=True)
class _Item:
    due: float
    number: int
    name: str = field(compare=False)
    work: Callable[[], object] = field(compare=False)
    failures: int = field(default=0, compare=False)


class InlineDispatcher:
    """Puts work aside until `drain` or the thread of `working` does it. Never in the request that asked for it."""

    def __init__(self) -> None:
        self._items: list[_Item] = []
        self._numbers = count()
        self._changed = Condition()
        self._stopping = False
        self._hands: Hands | None = None

    def connect(self, hands: Hands) -> None:
        """It comes later, because whoever does the work needs the dispatcher, too."""
        self._hands = hands

    def advance_run(self, run_id: str, *, follow_up: bool = True) -> None:  # noqa: ARG002
        self._put(f"advance:{run_id}", lambda: self._connected().advance(run_id))

    def render_scene(self, job_id: str, attempt: int = 1, delay_seconds: float = 0) -> None:
        self._put(f"render:{job_id}:{attempt}", partial(self._render, job_id, attempt), delay_seconds)

    def compensate(self, task_id: str) -> None:
        self._put(f"compensate:{task_id}", lambda: self._connected().compensate(task_id))

    def drain(self) -> None:
        """Do all there is, and what comes of it. For tests: what goes wrong is raised."""
        while self._items:
            sleep(max(0, self._items[0].due - monotonic()))
            self._take().work()

    @contextmanager
    def working(self) -> Iterator[None]:
        """Do the work in a thread of its own as it comes, and begin with what the last process left. At the end, what
        is due is still done. What has to wait is left to the next process: the database knows of it."""
        self._stopping = False
        self._put("recover", self._recover)
        thread = Thread(target=self._work, name="inline-worker")
        thread.start()
        try:
            yield
        finally:
            with self._changed:
                self._stopping = True
                self._changed.notify()
            thread.join()

    def _work(self) -> None:
        while (item := self._next()) is not None:
            try:
                item.work()
            except Exception:
                log.exception("a piece of work failed: %s", item.name)
                if item.failures < len(PAUSES):  # all work can be done again: each step first looks at what is saved
                    self._put(item.name, item.work, PAUSES[item.failures], item.failures + 1)

    def _next(self) -> _Item | None:
        """Waits until something is due. None: the thread has to stop."""
        with self._changed:
            while True:
                wait = self._items[0].due - monotonic() if self._items else None
                if wait is not None and wait <= 0:
                    return self._take()
                if self._stopping:
                    return None
                self._changed.wait(wait)

    def _take(self) -> _Item:
        with self._changed:
            return heappop(self._items)

    def _put(self, name: str, work: Callable[[], object], delay_seconds: float = 0, failures: int = 0) -> None:
        """What waits under this name already isn't doubled."""
        with self._changed:
            if all(item.name != name for item in self._items):
                heappush(self._items, _Item(monotonic() + delay_seconds, next(self._numbers), name, work, failures))
                self._changed.notify()

    def _render(self, job_id: str, attempt: int) -> None:
        seconds = self._connected().render(job_id, attempt)
        if seconds is not None:
            self.render_scene(job_id, attempt, seconds)

    def _recover(self) -> None:
        if self._stopping:
            return
        try:
            self._connected().recover()
        finally:
            self._put("recover", self._recover, RECOVER_SECONDS)

    def _connected(self) -> Hands:
        if self._hands is None:
            raise RuntimeError("connect() was not called")
        return self._hands
