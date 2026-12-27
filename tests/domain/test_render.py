import pytest
from pydantic import ValidationError

from studio.domain import (
    CompensationKind,
    CompensationTask,
    RenderErrorKind,
    RenderFailure,
    RenderJob,
    VideoModelConfig,
    idempotency_key,
)
from tests.builders import NOW, RUN_ID, make_job, make_result, make_video_model

VIDEO_MODEL = make_video_model()
KEY = idempotency_key(RUN_ID, 1, "s01", VIDEO_MODEL)


def test_the_same_work_always_has_the_same_key() -> None:
    assert idempotency_key(RUN_ID, 1, "s01", make_video_model()) == KEY


def test_the_key_outlives_a_trip_through_json() -> None:
    saved = VideoModelConfig.model_validate_json(VIDEO_MODEL.model_dump_json())
    assert idempotency_key(RUN_ID, 1, "s01", saved) == KEY


@pytest.mark.parametrize("price", ["0.050", "5E-2", "0.05000"])
def test_the_same_price_written_differently_has_the_same_key(price: str) -> None:
    assert idempotency_key(RUN_ID, 1, "s01", make_video_model(cost_per_second_usd=price)) == KEY


def test_the_key_is_pinned() -> None:
    """A changed recipe would give work already paid for a new name, and a provider would bill it again."""
    assert KEY == "9693ff1d35fdcaae7fe2386a79ecef1f40ddea371496387ff2dd1e9c4791feb4"


@pytest.mark.parametrize(
    ("run_id", "script_version", "scene_id", "video_model"),
    [
        ("another-run", 1, "s01", VIDEO_MODEL),
        (RUN_ID, 2, "s01", VIDEO_MODEL),
        (RUN_ID, 1, "s02", VIDEO_MODEL),
        (RUN_ID, 1, "s01", make_video_model(resolution="1920x1080")),
    ],
)
def test_other_work_has_another_key(
    run_id: str, script_version: int, scene_id: str, video_model: VideoModelConfig
) -> None:
    assert idempotency_key(run_id, script_version, scene_id, video_model) != KEY


@pytest.mark.parametrize("failure", [None, RenderFailure(kind=RenderErrorKind.CONFLICT, message="no")])
def test_a_job_outlives_a_trip_through_json(failure: RenderFailure | None) -> None:
    job = make_job(failure=failure)
    assert RenderJob.model_validate_json(job.model_dump_json()) == job


@pytest.mark.parametrize("key", ["render-1", KEY[:-1], KEY.upper(), KEY + "\n"])
def test_a_key_that_is_not_a_digest_is_refused(key: str) -> None:
    with pytest.raises(ValidationError):
        make_job(idempotency_key=key)


def test_attempts_are_counted_from_one() -> None:
    with pytest.raises(ValidationError):
        make_job(attempt=0)


@pytest.mark.parametrize("seconds", [0, -1, float("inf")])
def test_a_clip_has_a_length(seconds: float) -> None:
    with pytest.raises(ValidationError):
        make_result(duration_seconds=seconds)


def test_compensation_deletes_objects_or_keeps_clips() -> None:
    fields = {"id": "t1", "run_id": RUN_ID, "object_keys": ["tmp/a"], "reason": "cancelled", "created_at": NOW}
    for kind in ("delete_objects", "keep_clips"):
        assert CompensationTask.model_validate(fields | {"kind": kind}).kind is CompensationKind(kind)
    with pytest.raises(ValidationError):
        CompensationTask.model_validate(fields | {"kind": "archive"})
