"""Valid domain objects for tests. Name only the fields a test is about: `make_scene(duration_seconds=0)`."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from studio.domain import (
    CharacterSpec,
    EvidenceRef,
    FilmScript,
    PolicyInput,
    SceneSpec,
    VideoModelConfig,
)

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
