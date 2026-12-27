"""What the API answers with, where a domain model alone isn't enough."""

from studio.domain import ApprovalGrant, AuditEvent, DomainModel, FilmRun, FilmScript, PolicyDecision, RenderJob, Text


class RunView(DomainModel):
    """A run and the newest of everything that belongs to it."""

    run: FilmRun
    script: FilmScript | None
    policy: PolicyDecision | None
    approval: ApprovalGrant | None
    jobs: tuple[RenderJob, ...]


class RunPage(DomainModel):
    """Runs, newest first. Ask for the next page with `before` = the last run's id."""

    runs: tuple[FilmRun, ...]


class AuditTrail(DomainModel):
    events: tuple[AuditEvent, ...]


class Health(DomainModel):
    status: Text = "ok"
