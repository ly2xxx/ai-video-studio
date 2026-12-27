"""The studio's vocabulary. Import it from here: `from studio.domain import FilmScript`."""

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
from studio.domain.script import CharacterSpec, EvidenceRef, FilmScript, SceneId, SceneSpec

__all__ = [
    "ApprovalDecision",
    "ApprovalGrant",
    "CharacterSpec",
    "CompensationKind",
    "CompensationStatus",
    "DomainModel",
    "EvidenceRef",
    "FilmScript",
    "JobStatus",
    "OutcomePath",
    "PolicyDecision",
    "PolicyInput",
    "PolicyViolation",
    "RenderErrorKind",
    "RunStatus",
    "SceneId",
    "SceneSpec",
    "Text",
    "UsdAmount",
    "UtcTime",
    "VideoModelConfig",
    "evolve",
    "new_id",
    "utc_now",
]
