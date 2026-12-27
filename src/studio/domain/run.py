"""A run, and the only steps its status may take."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Annotated, Self

from pydantic import Field, model_validator

from studio.domain.base import DomainModel, Text, UtcTime, evolve
from studio.domain.enums import OutcomePath, RunStatus
from studio.domain.policy import VideoModelConfig

ALLOWED_TRANSITIONS: Mapping[RunStatus, frozenset[RunStatus]] = MappingProxyType(
    {
        RunStatus.CREATED: frozenset({RunStatus.DRAFTING, RunStatus.CANCELLED, RunStatus.FAILED}),
        RunStatus.DRAFTING: frozenset(
            {
                RunStatus.AWAITING_APPROVAL,
                RunStatus.RENDERING,  # approved without asking a person
                RunStatus.STOPPED_WITHOUT_RENDER,
                RunStatus.CANCELLED,
                RunStatus.FAILED,
            }
        ),
        RunStatus.AWAITING_APPROVAL: frozenset(
            {
                RunStatus.DRAFTING,  # changes were asked for
                RunStatus.RENDERING,
                RunStatus.STOPPED_WITHOUT_RENDER,
                RunStatus.CANCELLED,
                RunStatus.FAILED,
            }
        ),
        RunStatus.RENDERING: frozenset(
            {RunStatus.HUMAN_TAKEOVER, RunStatus.ASSEMBLING, RunStatus.CANCELLED, RunStatus.FAILED}
        ),
        RunStatus.HUMAN_TAKEOVER: frozenset({RunStatus.RENDERING, RunStatus.CANCELLED, RunStatus.FAILED}),
        RunStatus.ASSEMBLING: frozenset({RunStatus.COMPLETED, RunStatus.CANCELLED, RunStatus.FAILED}),
        RunStatus.COMPLETED: frozenset(),
        RunStatus.STOPPED_WITHOUT_RENDER: frozenset(),
        RunStatus.CANCELLED: frozenset(),
        RunStatus.FAILED: frozenset(),
    }
)


class InvalidTransition(ValueError):
    def __init__(self, run_id: str, current: RunStatus, to: RunStatus) -> None:
        super().__init__(f"run {run_id} can't go from {current} to {to}")
        self.run_id = run_id
        self.current = current
        self.to = to


class FilmRun(DomainModel):
    id: Text
    brief: Text
    status: RunStatus = RunStatus.CREATED
    outcome: OutcomePath | None = None
    stop_reason: Text | None = None
    auto_approve_script: bool = False
    script_model: Text
    video_model: VideoModelConfig
    script_version: Annotated[int, Field(ge=1)] | None = None
    film_key: Text | None = None
    created_at: UtcTime
    updated_at: UtcTime

    @model_validator(mode="after")
    def _a_stop_says_why(self) -> Self:
        if self.status in {RunStatus.STOPPED_WITHOUT_RENDER, RunStatus.FAILED} and self.stop_reason is None:
            raise ValueError(f"a run that is {self.status} needs a stop_reason")
        return self


def transition(run: FilmRun, to: RunStatus, **changes: object) -> FilmRun:
    """The run with its next status. The caller sets `updated_at`, because this layer has no clock."""
    if to not in ALLOWED_TRANSITIONS[run.status]:
        raise InvalidTransition(run.id, run.status, to)
    return evolve(run, **changes, status=to)
