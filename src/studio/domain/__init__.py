"""The studio's vocabulary. Import it from here: `from studio.domain import FilmScript`."""

from studio.domain.audit import AuditEvent, ModelUsage, StateChange
from studio.domain.base import DomainModel, Text, UsdAmount, UtcTime, evolve, new_id, utc_now
from studio.domain.enums import (
    ApprovalDecision,
    CompensationKind,
    CompensationStatus,
    JobStatus,
    OutcomePath,
    RenderErrorKind,
    RunStatus,
)
from studio.domain.policy import ApprovalGrant, PolicyDecision, PolicyInput, PolicyViolation, VideoModelConfig
from studio.domain.render import (
    Attempt,
    CompensationTask,
    IdempotencyKey,
    RenderJob,
    RenderResult,
    RetryState,
    idempotency_key,
)
from studio.domain.review import (
    ApproveScript,
    EditRefused,
    EditScript,
    RejectScript,
    ReviewCommand,
    ReviseScript,
    ScriptReview,
    edited,
)
from studio.domain.run import ALLOWED_TRANSITIONS, FilmRun, InvalidTransition, transition
from studio.domain.script import CharacterSpec, EvidenceRef, FilmScript, SceneId, SceneSpec

__all__ = [
    "ALLOWED_TRANSITIONS",
    "ApprovalDecision",
    "ApprovalGrant",
    "ApproveScript",
    "Attempt",
    "AuditEvent",
    "CharacterSpec",
    "CompensationKind",
    "CompensationStatus",
    "CompensationTask",
    "DomainModel",
    "EditRefused",
    "EditScript",
    "EvidenceRef",
    "FilmRun",
    "FilmScript",
    "IdempotencyKey",
    "InvalidTransition",
    "JobStatus",
    "ModelUsage",
    "OutcomePath",
    "PolicyDecision",
    "PolicyInput",
    "PolicyViolation",
    "RejectScript",
    "RenderErrorKind",
    "RenderJob",
    "RenderResult",
    "RetryState",
    "ReviewCommand",
    "ReviseScript",
    "RunStatus",
    "SceneId",
    "SceneSpec",
    "ScriptReview",
    "StateChange",
    "Text",
    "UsdAmount",
    "UtcTime",
    "VideoModelConfig",
    "edited",
    "evolve",
    "idempotency_key",
    "new_id",
    "transition",
    "utc_now",
]
