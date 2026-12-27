"""Both adapters against a provider that answers as it is told, with no network."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from studio.domain import RenderErrorKind
from studio.gateways.catalog import DirectVideo, LiteLLMVideo
from studio.gateways.direct_video import DirectVideoAdapter
from studio.gateways.litellm_video import LiteLLMVideoAdapter
from studio.gateways.video import ProviderJob, VideoGateway, VideoGatewayError
from tests.builders import make_video_request

KEY = "not-a-real-key"
PROXY, VENDOR = "http://litellm.test:4000/v1", "https://video.test/api"
type Answer = httpx2.Response | Exception


class Provider:
    def __init__(self, *answers: Answer) -> None:
        self.asked: list[httpx2.Request] = []
        self._answers = iter(answers)

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.asked.append(request)
        answer = next(self._answers)
        if isinstance(answer, Exception):
            raise answer
        return answer


def says(http_status: int = 200, /, **body: Any) -> httpx2.Response:
    return httpx2.Response(http_status, json=body)


async def ask[T](kind: str, provider: Provider, call: Callable[[VideoGateway], Awaitable[T]]) -> T:
    shared: dict[str, Any] = {
        "id": "maker",
        "label": "Maker",
        "model": "clips-1",
        "api_key_env": "MAKER_KEY",
        "resolution": "1280x720",
        "cost_per_second_usd": "0.40",
    }
    async with httpx2.AsyncClient(transport=httpx2.MockTransport(provider)) as http:
        if kind == "litellm":
            proxy = LiteLLMVideo.model_validate(shared | {"kind": kind, "base_url": PROXY})
            return await call(LiteLLMVideoAdapter(http, proxy, SecretStr(KEY)))
        vendor = DirectVideo.model_validate(shared | {"kind": kind, "base_url": VENDOR, "dialect": "generic"})
        return await call(DirectVideoAdapter(http, vendor, SecretStr(KEY)))


def submit(kind: str, provider: Provider) -> ProviderJob:
    return asyncio.run(ask(kind, provider, lambda video: video.submit(make_video_request())))


def poll(kind: str, provider: Provider) -> ProviderJob:
    return asyncio.run(ask(kind, provider, lambda video: video.poll("job/1")))


def fetch(kind: str, provider: Provider, destination: Path) -> None:
    asyncio.run(ask(kind, provider, lambda video: video.fetch("job/1", destination)))


def refused(kind: str, answer: Answer) -> tuple[RenderErrorKind, str]:
    with pytest.raises(VideoGatewayError) as told:
        submit(kind, Provider(answer))
    assert KEY not in str(told.value)
    return told.value.failure.kind, str(told.value)


def test_litellm_is_asked_in_its_own_words() -> None:
    provider = Provider(says(id="video_1", object="video", status="queued", model="clips-1"))
    assert submit("litellm", provider) == ProviderJob(id="video_1", state="running")
    (asked,) = provider.asked
    assert (asked.method, str(asked.url)) == ("POST", f"{PROXY}/videos")
    assert json.loads(asked.content) == {
        "model": "clips-1",
        "prompt": "A snail crosses a road at dawn.",
        "seconds": "8",
        "size": "1280x720",
    }


def test_a_vendor_is_asked_in_its_dialect() -> None:
    provider = Provider(says(id="7", status="running"))
    assert submit("direct", provider) == ProviderJob(id="7", state="running")
    (asked,) = provider.asked
    assert (asked.method, str(asked.url)) == ("POST", f"{VENDOR}/jobs")
    assert json.loads(asked.content) == {
        "model": "clips-1",
        "prompt": "A snail crosses a road at dawn.",
        "duration": 8,
        "width": 1280,
        "height": 720,
    }


@pytest.mark.parametrize("kind", ["litellm", "direct"])
def test_the_same_work_is_handed_in_under_the_same_key(kind: str) -> None:
    status = "queued"
    provider = Provider(httpx2.ReadTimeout("late"), says(id="1", status=status))

    async def twice(video: VideoGateway) -> ProviderJob:
        with pytest.raises(VideoGatewayError, match="did not answer in time"):
            await video.submit(make_video_request())
        return await video.submit(make_video_request())

    assert asyncio.run(ask(kind, provider, twice)).id == "1"
    assert [asked.headers["Idempotency-Key"] for asked in provider.asked] == [make_video_request().idempotency_key] * 2
    assert {asked.headers["Authorization"] for asked in provider.asked} == {f"Bearer {KEY}"}


@pytest.mark.parametrize("kind", ["litellm", "direct"])
@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx2.ConnectError(KEY), (RenderErrorKind.TIMEOUT, "maker can't be reached")),
        (says(503), (RenderErrorKind.SERVER_ERROR, "maker answered 503")),
        (
            says(400, error={"message": f"{KEY} no", "type": "invalid_request_error", "code": "400"}),
            (RenderErrorKind.PROVIDER_REJECTED, "maker answered 400 (invalid_request_error)"),
        ),
        (
            says(400, error={"message": "ContentPolicyViolationError", "type": None, "code": "400"}),
            (RenderErrorKind.CONTENT_MODERATION, "maker answered 400"),
        ),
        (says(401, error={"code": f"bad {KEY}"}), (RenderErrorKind.PROVIDER_REJECTED, "maker answered 401")),
        (httpx2.Response(200, text="<html>"), (RenderErrorKind.SERVER_ERROR, "maker did not answer with a job")),
        (says(id="1"), (RenderErrorKind.SERVER_ERROR, "maker did not answer with a job")),
        (says(id="", status="queued"), (RenderErrorKind.SERVER_ERROR, "maker did not answer with a job")),
        (httpx2.DecodingError(KEY), (RenderErrorKind.SERVER_ERROR, "maker sent an answer that can't be read")),
    ],
)
def test_a_refusal_is_told_without_the_key(kind: str, answer: Answer, expected: tuple[RenderErrorKind, str]) -> None:
    assert refused(kind, answer) == expected


def test_a_word_that_nobody_knows_does_not_lose_a_job() -> None:
    """LiteLLM says `processing` for Google's models. Asking again would start, and bill, another job."""
    for word in ("processing", "napping"):
        assert submit("litellm", Provider(says(id="1", status=word))) == ProviderJob(id="1", state="running")


def test_a_vendor_may_write_what_it_does_not_know_as_null() -> None:
    provider = Provider(says(id="7", status="running", error_code=None, error_message=None, video_url=None))
    assert submit("direct", provider) == ProviderJob(id="7", state="running")


def test_moderation_can_come_after_the_job_was_taken() -> None:
    error = {"code": "SAFETY.INPUT.TEXT", "message": f"no, {KEY}"}
    provider = Provider(says(id="job/1", status="failed", error=error))
    failure = poll("litellm", provider).failure
    assert failure is not None
    assert failure.kind is RenderErrorKind.CONTENT_MODERATION
    assert failure.message == "maker could not make the clip (SAFETY.INPUT.TEXT)"
    assert provider.asked[0].url.raw_path == b"/v1/videos/job%2F1"

    failure = poll("direct", Provider(says(id="1", status="failed", error_code="internal"))).failure
    assert failure is not None
    assert failure.kind is RenderErrorKind.SERVER_ERROR


def test_a_job_that_fails_after_all_says_why(tmp_path: Path) -> None:
    provider = Provider(says(id="1", status="failed", error_code="content_policy"))
    with pytest.raises(VideoGatewayError, match="could not make the clip") as told:
        fetch("direct", provider, tmp_path / "s01.mp4")
    assert told.value.failure.kind is RenderErrorKind.CONTENT_MODERATION


def test_a_code_that_is_the_key_is_not_repeated() -> None:
    _, told = refused("litellm", says(401, error={"code": KEY}))
    assert "[key]" in told


def test_litellm_gives_the_clip_itself(tmp_path: Path) -> None:
    provider = Provider(says(id="job/1", status="completed"), httpx2.Response(200, content=b"clip"))
    fetch("litellm", provider, tmp_path / "s01.mp4")
    assert (tmp_path / "s01.mp4").read_bytes() == b"clip"
    assert str(provider.asked[1].url) == f"{PROXY}/videos/job%2F1/content"
    assert provider.asked[1].headers["Authorization"] == f"Bearer {KEY}"


def test_a_vendors_storage_is_not_given_the_key(tmp_path: Path) -> None:
    done = says(id="1", status="succeeded", video_url="https://storage.test/1.mp4")
    provider = Provider(done, httpx2.Response(200, content=b"clip"))
    fetch("direct", provider, tmp_path / "s01.mp4")
    assert (tmp_path / "s01.mp4").read_bytes() == b"clip"
    assert "Authorization" not in provider.asked[1].headers


def moved(to: str) -> httpx2.Response:
    return httpx2.Response(302, headers={"Location": to})


def test_a_clip_that_has_moved_is_followed_without_the_key(tmp_path: Path) -> None:
    done = says(id="1", status="succeeded", video_url="files/1.mp4")
    provider = Provider(done, moved("2.mp4"), moved("https://storage.test/x"), httpx2.Response(200, content=b"clip"))
    fetch("direct", provider, tmp_path / "s01.mp4")
    assert (tmp_path / "s01.mp4").read_bytes() == b"clip"
    asked = [(str(request.url), "Authorization" in request.headers) for request in provider.asked[1:]]
    assert asked == [
        (f"{VENDOR}/files/1.mp4", True),
        (f"{VENDOR}/files/2.mp4", True),
        ("https://storage.test/x", False),
    ]


@pytest.mark.parametrize(
    ("answers", "told"),
    [
        ([says(id="1", status="running")], "has no clip"),
        ([says(id="1", status="succeeded")], "has no clip"),
        ([says(id="1", status="succeeded", video_url="http://169.254.169.254/x")], "isn't safe"),
        ([says(id="1", status="succeeded", video_url="https://[x/1.mp4")], "isn't safe"),
        ([says(id="1", status="succeeded", video_url="https://x:y/1.mp4")], "can't be asked"),
        ([says(id="1", status="succeeded", video_url="1.mp4"), moved("http://169.254.169.254/x")], "isn't safe"),
        ([says(id="1", status="succeeded", video_url="1.mp4"), *[moved("1.mp4")] * 6], "in circles"),
        ([says(id="1", status="succeeded", video_url="1.mp4"), says(404)], "answered 404"),
        ([says(id="1", status="succeeded", video_url="1.mp4"), httpx2.ReadError("cut")], "can't be reached"),
    ],
)
def test_a_clip_that_does_not_come_leaves_nothing_behind(answers: list[Answer], told: str, tmp_path: Path) -> None:
    with pytest.raises(VideoGatewayError, match=told):
        fetch("direct", Provider(*answers), tmp_path / "s01.mp4")
    assert list(tmp_path.iterdir()) == []
