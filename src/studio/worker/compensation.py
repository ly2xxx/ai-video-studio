"""Tidies up after a run that stopped in the middle."""

from collections.abc import Callable
from datetime import datetime

from studio.artifacts import ArtifactStore
from studio.domain import CompensationStatus, evolve, utc_now
from studio.store.run_lock import RunLock
from studio.store.run_store import RunStore, Step


class Compensator:
    def __init__(
        self, store: RunStore, artifacts: ArtifactStore, lock: RunLock, clock: Callable[[], datetime] = utc_now
    ) -> None:
        self._store = store
        self._artifacts = artifacts
        self._lock = lock
        self._clock = clock

    def carry_out(self, task_id: str) -> None:
        """Called twice, it does nothing the second time. It waits for a step of the run that is still under way,
        because that one may be writing the very files that have to go."""
        with self._lock(self._store.get_compensation(task_id).run_id):
            task = self._store.get_compensation(task_id)
            if task.status is CompensationStatus.DONE:
                return
            self._artifacts.delete(task.object_keys)
            done = evolve(task, status=CompensationStatus.DONE, completed_at=self._clock())
            self._store.update_compensation(done, Step(actor="worker", node="compensate", event="tidied_up"))
