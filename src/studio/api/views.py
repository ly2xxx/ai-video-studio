"""What the API answers with, where a domain model alone isn't enough."""

from typing import Self

from pydantic import model_validator

from studio.domain import (
    ApprovalGrant,
    AuditEvent,
    DomainModel,
    FilmRun,
    FilmScript,
    NextStep,
    PolicyDecision,
    RenderJob,
    Text,
    UtcTime,
)


class RunView(DomainModel):
    """A run and the newest of everything that belongs to it."""

    run: FilmRun
    script: FilmScript | None
    policy: PolicyDecision | None
    approval: ApprovalGrant | None
    jobs: tuple[RenderJob, ...]
    """For each scene the job that counts now."""
    next_step: NextStep


class RunPage(DomainModel):
    """Runs, newest first. Ask for the next page with `before` = the last run's id."""

    runs: tuple[FilmRun, ...]


class ResumeScene(DomainModel):
    """What a person changes so that a scene that failed can work."""

    prompt: Text | None = None
    video_profile: Text | None = None

    @model_validator(mode="after")
    def _something_changes(self) -> Self:
        if self.prompt is None and self.video_profile is None:
            raise ValueError("change the prompt or the model")
        return self


class FilmLinks(DomainModel):
    """They work without a token, until `expires_at`."""

    video_url: Text
    download_url: Text
    """The same film, which the browser saves instead of playing it."""
    expires_at: UtcTime


class AuditTrail(DomainModel):
    events: tuple[AuditEvent, ...]


class Health(DomainModel):
    status: Text = "ok"
