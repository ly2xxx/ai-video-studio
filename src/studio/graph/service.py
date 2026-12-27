"""What a person can ask of a run. It only saves and queues, so a request is answered at once."""

from collections.abc import Sequence

from studio.artifacts import ArtifactStore, source_key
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
from studio.store.run_store import RunStore, Step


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
        for source in sources:
            self._artifacts.put(source_key(run.id, source.name), source.data, "application/octet-stream")
        self._store.create_run(run, Step(actor=actor, node="api", event="run_created"))
        self._dispatcher.advance_run(run.id)
        return run

    def review(self, run_id: str, command: ReviewCommand, actor: str) -> None:
        """Raises `StaleReview`, `AlreadyRecorded`, or `EditRefused`."""
        if isinstance(command, EditScript):
            edited(self._store.get_script(run_id, command.script_version), command)
        step = Step(actor=actor, node="api", event=f"review_{command.action}")
        self._store.save_review(run_id, ScriptReview(command=command, actor=actor), step)
        self._dispatcher.advance_run(run_id)
