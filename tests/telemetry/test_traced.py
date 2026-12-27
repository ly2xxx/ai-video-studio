"""What a span says, and what it must not say."""

import asyncio
from collections.abc import Callable, Coroutine
from contextlib import suppress
from pathlib import Path
from typing import Any

import pytest

from studio.domain import ModelUsage, RenderErrorKind, RenderFailure
from studio.gateways.errors import ModelUnavailable
from studio.gateways.scripting import ScriptReply, ScriptRequest
from studio.gateways.video import ProviderJob, VideoGatewayError, VideoRequest
from studio.telemetry.traced import TracedScripting, TracedVideo
from tests.builders import make_script_request, make_video_model, make_video_request
from tests.telemetry.spans import Recorder

BLOCKED = RenderFailure(kind=RenderErrorKind.CONTENT_MODERATION, message="the provider said something long")


class Provider:
    def __init__(self, answer: ProviderJob | None = None) -> None:
        self._answer = answer

    def _tell(self) -> ProviderJob:
        if self._answer is None:
            raise VideoGatewayError(BLOCKED)
        return self._answer

    async def submit(self, request: VideoRequest) -> ProviderJob:  # noqa: ARG002
        return self._tell()

    async def poll(self, provider_job_id: str) -> ProviderJob:  # noqa: ARG002
        return self._tell()

    async def fetch(self, provider_job_id: str, destination: Path) -> None:  # noqa: ARG002
        self._tell()


@pytest.fixture
def seen() -> Recorder:
    return Recorder()


def traced(provider: Provider, seen: Recorder) -> TracedVideo:
    return TracedVideo(provider, make_video_model(), seen.tracer)


def test_handing_in_a_clip_says_what_it_costs(seen: Recorder) -> None:
    job = ProviderJob(id="job", state="running")
    assert asyncio.run(traced(Provider(job), seen).submit(make_video_request())) == job
    model = make_video_model()
    assert seen.only() == (
        "video.submit",
        {
            "gen_ai.request.model": model.model,
            "studio.cost_usd": float(8 * model.cost_per_second_usd),
            "studio.outcome": "running",
        },
        True,
    )


@pytest.mark.parametrize("answer", [None, ProviderJob(id="job", state="failed", failure=BLOCKED)])
def test_a_refused_clip_costs_nothing(seen: Recorder, answer: ProviderJob | None) -> None:
    with suppress(VideoGatewayError):
        asyncio.run(traced(Provider(answer), seen).submit(make_video_request()))
    _, attributes, ok = seen.only()
    assert "studio.cost_usd" not in attributes
    assert not ok


def test_a_call_that_is_cut_off_did_not_work(seen: Recorder) -> None:
    class Slow(Provider):
        async def fetch(self, provider_job_id: str, destination: Path) -> None:  # noqa: ARG002
            await asyncio.sleep(60)

    async def stop() -> None:
        async with asyncio.timeout(0.01):
            await traced(Slow(), seen).fetch("job", Path("clip.mp4"))

    with pytest.raises(TimeoutError):
        asyncio.run(stop())
    assert seen.only() == ("video.fetch", {"error.type": "CancelledError"}, False)


def test_asking_leaves_a_span_only_when_the_waiting_is_over(seen: Recorder) -> None:
    asyncio.run(traced(Provider(ProviderJob(id="job", state="running")), seen).poll("job"))
    assert seen.spans == ()
    asyncio.run(traced(Provider(ProviderJob(id="job", state="failed", failure=BLOCKED)), seen).poll("job"))
    assert seen.only() == ("video.poll", {"studio.outcome": "failed", "error.type": "content_moderation"}, False)


@pytest.mark.parametrize("call", ["submit", "poll", "fetch"])
def test_a_refusal_has_its_kind_and_not_its_words(seen: Recorder, call: str) -> None:
    video = traced(Provider(), seen)
    calls: dict[str, Callable[[], Coroutine[Any, Any, object]]] = {
        "submit": lambda: video.submit(make_video_request()),
        "poll": lambda: video.poll("job"),
        "fetch": lambda: video.fetch("job", Path("clip.mp4")),
    }
    with pytest.raises(VideoGatewayError):
        asyncio.run(calls[call]())
    name, attributes, ok = seen.only()
    assert (name, attributes["error.type"], ok) == (f"video.{call}", "content_moderation", False)
    assert "something long" not in seen.spans[0].to_json()


def test_a_script_that_failed_still_says_what_it_cost(seen: Recorder) -> None:
    usage = ModelUsage(model="m", prompt_tokens=9, completion_tokens=1, estimated_cost_usd="0.01")

    class Broken:
        def write(self, request: ScriptRequest) -> ScriptReply:
            raise ModelUnavailable(f"no answer to {request.brief}", usage)

    request = make_script_request()
    with pytest.raises(ModelUnavailable):
        TracedScripting(Broken(), seen.tracer).write(request)
    _, attributes, ok = seen.only()
    assert attributes == {
        "studio.script_version": 1,
        "gen_ai.request.model": "m",
        "gen_ai.usage.input_tokens": 9,
        "gen_ai.usage.output_tokens": 1,
        "studio.cost_usd": 0.01,
        "error.type": "ModelUnavailable",
    }
    assert not ok
    assert request.brief not in seen.spans[0].to_json()
