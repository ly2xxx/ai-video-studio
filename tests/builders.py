"""Valid domain objects for tests. Name only the fields a test is about: `make_scene(duration_seconds=0)`."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from studio.domain import (
    ApprovalDecision,
    ApprovalGrant,
    CharacterSpec,
    CompensationKind,
    CompensationTask,
    EvidenceRef,
    FilmRun,
    FilmScript,
    PolicyDecision,
    PolicyInput,
    PolicyViolation,
    RenderJob,
    RenderResult,
    SceneSpec,
    VideoModelConfig,
    idempotency_key,
)
from studio.gateways.scripting import ScriptDraft, ScriptRequest
from studio.gateways.video import VideoRequest

NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
RUN_ID = "0123456789abcdef0123456789abcdef"


def make_evidence(**fields: Any) -> EvidenceRef:
    return EvidenceRef(
        **{"id": "e1", "source_name": "snails.md", "chunk_id": "c1", "quote": "Snails are slow.", "score": 0.9} | fields
    )


def make_character(**fields: Any) -> CharacterSpec:
    return CharacterSpec(**{"id": "snail", "name": "Sam", "description": "A snail with an orange shell."} | fields)


def make_scene(**fields: Any) -> SceneSpec:
    defaults = {
        "id": "s01",
        "title": "The road",
        "prompt": "A snail crosses a road at dawn.",
        "narration": "Sam sets off early.",
        "duration_seconds": 8,
        "character_ids": ("snail",),
        "evidence_ids": ("e1",),
    }
    return SceneSpec(**defaults | fields)


def make_script(**fields: Any) -> FilmScript:
    defaults = {
        "version": 1,
        "title": "The Slow Road",
        "logline": "A snail crosses a road.",
        "characters": (make_character(),),
        "scenes": (make_scene(),),
        "evidence": (make_evidence(),),
    }
    return FilmScript(**defaults | fields)


def make_video_model(**fields: Any) -> VideoModelConfig:
    defaults = {
        "profile": "mock",
        "provider": "mock",
        "model": "mock-video",
        "resolution": "1280x720",
        "cost_per_second_usd": Decimal("0.05"),
        "keeps_idempotency_key": True,
    }
    return VideoModelConfig(**defaults | fields)


def make_policy_input(**fields: Any) -> PolicyInput:
    defaults = {
        "run_id": RUN_ID,
        "script": make_script(),
        "video_model": make_video_model(),
        "auto_approve_script": False,
    }
    return PolicyInput(**defaults | fields)


def make_run(**fields: Any) -> FilmRun:
    defaults = {
        "id": RUN_ID,
        "brief": "A film about a snail.",
        "script_model": "mock",
        "video_model": make_video_model(),
        "created_at": NOW,
        "updated_at": NOW,
    }
    return FilmRun(**defaults | fields)


def make_job(**fields: Any) -> RenderJob:
    defaults = {
        "id": "job-1",
        "run_id": RUN_ID,
        "script_version": 1,
        "scene_id": "s01",
        "video_model": make_video_model(),
        "idempotency_key": idempotency_key(RUN_ID, 1, "s01", make_video_model()),
        "created_at": NOW,
        "updated_at": NOW,
    }
    return RenderJob(**defaults | fields)


def make_result(**fields: Any) -> RenderResult:
    defaults = {
        "job_id": "job-1",
        "run_id": RUN_ID,
        "scene_id": "s01",
        "idempotency_key": make_job().idempotency_key,
        "clip_key": "runs/r/clips/a.mp4",
        "duration_seconds": 8.0,
        "cost_usd": Decimal("0.40"),
        "created_at": NOW,
    }
    return RenderResult(**defaults | fields)


def make_decision(*problems: str) -> PolicyDecision:
    return PolicyDecision(
        allow=not problems,
        violations=tuple(PolicyViolation(rule="max_scenes", message=problem) for problem in problems),
        policy_version="1",
        estimated_render_cost_usd=Decimal("0.40"),
    )


def make_grant(**fields: Any) -> ApprovalGrant:
    defaults = {
        "run_id": RUN_ID,
        "script_version": 1,
        "decision": ApprovalDecision.APPROVED,
        "actor": "mara",
        "decided_at": NOW,
    }
    return ApprovalGrant(**defaults | fields)


def make_compensation(**fields: Any) -> CompensationTask:
    defaults = {
        "id": "task-1",
        "run_id": RUN_ID,
        "kind": CompensationKind.DELETE_OBJECTS,
        "object_keys": ("tmp/r/a.mp4",),
        "reason": "the run was cancelled",
        "created_at": NOW,
    }
    return CompensationTask(**defaults | fields)


def make_draft(**fields: Any) -> ScriptDraft:
    script = make_script()
    return ScriptDraft(**{name: getattr(script, name) for name in ScriptDraft.model_fields} | fields)


def make_script_request(**fields: Any) -> ScriptRequest:
    defaults = {"run_id": RUN_ID, "brief": "A film about a snail.", "evidence": (make_evidence(),), "version": 1}
    return ScriptRequest(**defaults | fields)


def make_video_request(**fields: Any) -> VideoRequest:
    defaults = {
        "idempotency_key": idempotency_key(RUN_ID, 1, "s01", make_video_model()),
        "prompt": "A snail crosses a road at dawn.",
        "duration_seconds": 8,
        "resolution": "1280x720",
    }
    return VideoRequest(**defaults | fields)
