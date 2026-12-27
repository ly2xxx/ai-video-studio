import asyncio
from pathlib import Path

import pytest
from pydantic import ValidationError

from studio.domain import RenderErrorKind, RenderFailure
from studio.ffmpeg import Ffmpeg
from studio.gateways.clip_makers import BytesClipMaker, FfmpegClipMaker
from studio.gateways.mock_video import MockFailure, MockVideoAdapter
from studio.gateways.video import ProviderJob, VideoGatewayError
from tests.builders import make_video_request

REQUEST = make_video_request()


def submit(video: MockVideoAdapter, prompt: str = REQUEST.prompt) -> ProviderJob:
    return asyncio.run(video.submit(make_video_request(prompt=prompt)))


@pytest.mark.parametrize(("state", "failed"), [("running", True), ("succeeded", True), ("failed", False)])
def test_a_job_has_a_failure_exactly_when_it_failed(state: str, failed: bool) -> None:
    failure = RenderFailure(kind=RenderErrorKind.TIMEOUT, message="too slow") if failed else None
    with pytest.raises(ValidationError):
        ProviderJob.model_validate({"id": "j", "state": state, "failure": failure})


def test_the_same_key_is_one_job_and_one_bill() -> None:
    video = MockVideoAdapter(BytesClipMaker())
    assert submit(video) == submit(video)
    assert video.billed == [REQUEST.idempotency_key]
    asyncio.run(video.submit(make_video_request(idempotency_key="another")))
    assert video.billed == [REQUEST.idempotency_key, "another"]


@pytest.mark.parametrize(("word", "bills"), [("[busy]", 0), ("[lost]", 1)])
def test_it_fails_once_and_then_works(word: str, bills: int) -> None:
    video = MockVideoAdapter(BytesClipMaker())
    with pytest.raises(VideoGatewayError) as told:
        submit(video, f"A snail {word}")
    assert told.value.failure.kind.is_transient
    assert len(video.billed) == bills
    submit(video, f"A snail {word}")
    assert video.billed == [REQUEST.idempotency_key]


def test_a_blocked_clip_fails_later_and_costs_nothing() -> None:
    video = MockVideoAdapter(BytesClipMaker())
    job = asyncio.run(video.poll(submit(video, "A snail [blocked]").id))
    assert job.failure is not None
    assert job.failure.kind is RenderErrorKind.CONTENT_MODERATION
    assert video.billed == []
    another = MockVideoAdapter(BytesClipMaker())  # after the process was started again
    assert asyncio.run(another.poll(job.id)) == job


def test_a_job_that_failed_later_can_be_handed_in_again() -> None:
    failures = {"snail": (MockFailure(RenderErrorKind.SERVER_ERROR, "poll"),)}
    video = MockVideoAdapter(BytesClipMaker(), failures)
    states = [asyncio.run(video.poll(submit(video).id)).state for _ in range(2)]
    assert states == ["failed", "succeeded"]
    assert video.billed == [REQUEST.idempotency_key]


def test_a_job_outlives_the_process_that_handed_it_in(tmp_path: Path) -> None:
    job = submit(MockVideoAdapter(BytesClipMaker()))
    another = MockVideoAdapter(BytesClipMaker())
    assert asyncio.run(another.poll(job.id)).state == "succeeded"
    asyncio.run(another.fetch(job.id, tmp_path / "s01.mp4"))
    assert (tmp_path / "s01.mp4").read_text() == f"clip {REQUEST.idempotency_key} 8s 1280x720"
    with pytest.raises(VideoGatewayError):
        asyncio.run(another.fetch("video_1", tmp_path / "s01.mp4"))


def test_a_clip_that_cannot_be_made_is_the_providers_failure(tmp_path: Path) -> None:
    video = MockVideoAdapter(FfmpegClipMaker(Ffmpeg("/nowhere/ffmpeg")))
    with pytest.raises(VideoGatewayError) as told:
        asyncio.run(video.fetch(submit(video).id, tmp_path / "s01.mp4"))
    assert told.value.failure.kind is RenderErrorKind.PROVIDER_REJECTED
    assert list(tmp_path.iterdir()) == []
