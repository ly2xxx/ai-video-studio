"""What a person can ask of a run. It only saves and queues, so a request is answered at once."""

import logging
from collections.abc import Iterable, Sequence

from sqlalchemy.exc import SQLAlchemyError

from studio.artifacts import ArtifactStore, ArtifactStoreUnavailable, source_key
from studio.domain import (
    DomainModel,
    EditScript,
    FilmRun,
    ReviewCommand,
    ScriptReview,
    Text,
    VideoModelConfig,
    edited,
    new_id,
    utc_now,
)
from studio.graph.dispatcher import RenderDispatcher
from studio.store.run_store import RunNotFound, RunStore, Step

log = logging.getLogger(__name__)


class NewRun(DomainModel):
    brief: Text
    script_model: Text
    video_model: VideoModelConfig
    auto_approve_script: bool = False


class SourceFile(DomainModel):
    name: Text
    data: bytes


class RunService:
    def __init__(self, store: RunStore, artifacts: ArtifactStore, dispatcher: RenderDispatcher) -> None:
        self._store = store
        self._artifacts = artifacts
        self._dispatcher = dispatcher

    def start(self, request: NewRun, sources: Sequence[SourceFile], actor: str) -> FilmRun:
        now = utc_now()
        run = FilmRun(id=new_id(), created_at=now, updated_at=now, **dict(request))
        files = {source_key(run.id, source.name): source.data for source in sources}
        try:
            for key, data in files.items():
                self._artifacts.put(key, data, "application/octet-stream")
            self._store.create_run(run, Step(actor=actor, node="api", event="run_created"))
        except Exception:
            self._forget_files(run.id, files)
            raise
        self._dispatcher.advance_run(run.id)
        return run

    def _forget_files(self, run_id: str, keys: Iterable[str]) -> None:
        """No run knows these files, so nothing would ever clean them up. An answer can get lost after the run was
        saved, so they go only when the database says that there is no such run."""
        try:
            self._store.get_run(run_id)
        except RunNotFound:
            try:
                self._artifacts.delete(keys)
            except ArtifactStoreUnavailable as error:
                log.warning("the files of run %s, which was not started, stay: %s", run_id, error)
        except SQLAlchemyError as error:
            log.warning("can't tell whether run %s was saved, so its files stay: %s", run_id, type(error).__name__)

    def review(self, run_id: str, command: ReviewCommand, actor: str) -> None:
        """Raises `StaleReview`, `AlreadyRecorded`, or `EditRefused`."""
        if isinstance(command, EditScript):
            edited(self._store.get_script(run_id, command.script_version), command)
        step = Step(actor=actor, node="api", event=f"review_{command.action}")
        self._store.save_review(run_id, ScriptReview(command=command, actor=actor), step)
        self._dispatcher.advance_run(run_id)
