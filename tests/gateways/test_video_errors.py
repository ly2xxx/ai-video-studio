import asyncio

import httpx2
import pytest

from studio.domain import RenderErrorKind
from studio.gateways.clip_makers import BytesClipMaker
from studio.gateways.mock_video import MockFailure, MockVideoAdapter
from studio.gateways.video import VideoGatewayError
from studio.gateways.video_errors import failure_kind, refusal_kind
from tests.builders import make_video_request
from tests.gateways.test_http_video import Answer, Provider, says, submit


@pytest.mark.parametrize(
    ("status", "words", "kind"),
    [
        (408, "", RenderErrorKind.TIMEOUT),
        (429, "too many videos about safety", RenderErrorKind.RATE_LIMITED),
        (500, "moderation service is down", RenderErrorKind.SERVER_ERROR),
        (503, "", RenderErrorKind.SERVER_ERROR),
        (400, "moderation_blocked", RenderErrorKind.CONTENT_MODERATION),
        (400, "litellm.ContentPolicyViolationError", RenderErrorKind.CONTENT_MODERATION),
        (422, "SAFETY.INPUT.TEXT", RenderErrorKind.CONTENT_MODERATION),
        (400, "unknown parameter safety_identifier", RenderErrorKind.PROVIDER_REJECTED),
        (409, "", RenderErrorKind.CONFLICT),
        (401, "", RenderErrorKind.PROVIDER_REJECTED),
        (302, "", RenderErrorKind.PROVIDER_REJECTED),
        (500, "No video data found in completed operation", RenderErrorKind.CONTENT_MODERATION),
    ],
)
def test_a_refused_call(status: int, words: str, kind: RenderErrorKind) -> None:
    assert refusal_kind(status, words) is kind


@pytest.mark.parametrize(
    ("code", "message", "kind"),
    [
        ("SAFETY.OUTPUT.VIDEO", "", RenderErrorKind.CONTENT_MODERATION),
        ("400", "blocked by our content policy", RenderErrorKind.CONTENT_MODERATION),
        ("INTERNAL.BAD_OUTPUT", "", RenderErrorKind.SERVER_ERROR),
        ("", "the job timed out", RenderErrorKind.SERVER_ERROR),
        ("internal_server_error", "", RenderErrorKind.SERVER_ERROR),
        ("unsupported_size", "not for a film in a server room", RenderErrorKind.PROVIDER_REJECTED),
        ("", "the observer is too small", RenderErrorKind.PROVIDER_REJECTED),
        ("", "", RenderErrorKind.PROVIDER_REJECTED),
    ],
)
def test_a_job_that_failed_later(code: str, message: str, kind: RenderErrorKind) -> None:
    assert failure_kind(code, message) is kind


def test_mock_answer_failure_is_lost() -> None:
    lost, busy = MockFailure(RenderErrorKind.TIMEOUT, "answer"), MockFailure(RenderErrorKind.RATE_LIMITED)
    video = MockVideoAdapter(BytesClipMaker(), {"[lost]": (lost,), "[busy]": (busy,)})
    order = make_video_request(prompt="A [lost] road.")
    with pytest.raises(VideoGatewayError) as told:
        asyncio.run(video.submit(order))
    assert told.value.answer_lost
    assert video.billed == [order.idempotency_key]

    with pytest.raises(VideoGatewayError) as told:
        asyncio.run(video.submit(make_video_request(prompt="A [busy] road.", idempotency_key="another")))
    assert not told.value.answer_lost


@pytest.mark.parametrize("kind", ["litellm", "direct"])
@pytest.mark.parametrize(
    ("answer", "failure", "lost"),
    [
        (httpx2.ConnectError("no"), RenderErrorKind.TIMEOUT, False),
        (httpx2.ConnectTimeout("no"), RenderErrorKind.TIMEOUT, False),
        (httpx2.PoolTimeout("no"), RenderErrorKind.TIMEOUT, False),
        (says(429), RenderErrorKind.RATE_LIMITED, False),
        (says(400), RenderErrorKind.PROVIDER_REJECTED, False),
        (says(404), RenderErrorKind.PROVIDER_REJECTED, False),
        (httpx2.ReadTimeout("late"), RenderErrorKind.TIMEOUT, True),
        (httpx2.WriteTimeout("late"), RenderErrorKind.TIMEOUT, True),
        (httpx2.ReadError("gone"), RenderErrorKind.TIMEOUT, True),
        (httpx2.RemoteProtocolError("gone"), RenderErrorKind.TIMEOUT, True),
        (httpx2.DecodingError("what"), RenderErrorKind.SERVER_ERROR, True),
        (says(200), RenderErrorKind.SERVER_ERROR, True),
        (says(408), RenderErrorKind.TIMEOUT, True),
        (says(500), RenderErrorKind.SERVER_ERROR, True),
        (says(503), RenderErrorKind.SERVER_ERROR, True),
        (says(504), RenderErrorKind.SERVER_ERROR, True),
    ],
)
def test_http_lost_classification(kind: str, answer: Answer, failure: RenderErrorKind, lost: bool) -> None:
    with pytest.raises(VideoGatewayError) as told:
        submit(kind, Provider(answer))
    assert (told.value.failure.kind, told.value.answer_lost) == (failure, lost)
