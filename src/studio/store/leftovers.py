"""What a run leaves behind when it stops in the middle. It is written down with the stop itself, so it isn't lost."""

from collections.abc import Sequence
from datetime import datetime

from studio.artifacts import captions_key, film_key
from studio.domain import (
    CompensationKind,
    CompensationStatus,
    CompensationTask,
    FilmRun,
    RenderResult,
    RunStatus,
    new_id,
)

STOPS = frozenset({RunStatus.HUMAN_TAKEOVER, RunStatus.CANCELLED, RunStatus.FAILED})


def left_behind(run: FilmRun, to: RunStatus, clips: Sequence[RenderResult], at: datetime) -> list[CompensationTask]:
    """`run` as it was before the stop."""
    tasks: list[CompensationTask] = []
    if to not in STOPS:
        return tasks
    reason = f"the run went from {run.status} to {to}"
    if clips:
        keep = CompensationTask(
            id=new_id(),
            run_id=run.id,
            kind=CompensationKind.KEEP_CLIPS,
            object_keys=tuple(clip.clip_key for clip in clips),
            reason=reason,
            status=CompensationStatus.DONE,  # they are where they should be
            created_at=at,
            completed_at=at,
        )
        tasks.append(keep)
    if run.status is RunStatus.ASSEMBLING and run.script_version is not None:
        half_done = (film_key(run.id, run.script_version), captions_key(run.id, run.script_version))
        delete = CompensationTask(
            id=new_id(),
            run_id=run.id,
            kind=CompensationKind.DELETE_OBJECTS,
            object_keys=half_done,
            reason=reason,
            created_at=at,
        )
        tasks.append(delete)
    return tasks
