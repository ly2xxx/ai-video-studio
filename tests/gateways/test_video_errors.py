import pytest

from studio.domain import RenderErrorKind
from studio.gateways.video_errors import failure_kind, refusal_kind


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
