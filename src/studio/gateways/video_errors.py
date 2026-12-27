"""From the many ways a provider says no to the six kinds that the studio acts on."""

import re

from studio.domain import RenderErrorKind

BLOCKED = re.compile(r"moderation|content.?policy|safety(?!.?identifier)|copyright", re.IGNORECASE)
WITHHELD = re.compile(r"no (?:video|response) data", re.IGNORECASE)
"""LiteLLM's words when Google's filter has taken the clip out of a job that is done. They come with a 500."""
OUT_OF_ORDER = re.compile(
    r"(?<![a-z])(?:internal|server|time.?out|timed.?out|unavailable|overloaded|capacity)(?![a-z])", re.IGNORECASE
)


def refusal_kind(status: int, words: str) -> RenderErrorKind:
    """A call was answered with an error. `words` is all the text in it: vendors put their reason in any field."""
    if status == 408:
        return RenderErrorKind.TIMEOUT
    if status == 429:
        return RenderErrorKind.RATE_LIMITED
    if WITHHELD.search(words):
        return RenderErrorKind.CONTENT_MODERATION
    if status >= 500:
        return RenderErrorKind.SERVER_ERROR
    if BLOCKED.search(words):
        return RenderErrorKind.CONTENT_MODERATION
    return RenderErrorKind.CONFLICT if status == 409 else RenderErrorKind.PROVIDER_REJECTED


def failure_kind(code: str, message: str) -> RenderErrorKind:
    """A job was taken, and failed later. The message counts only without a code: it can repeat the scene's prompt."""
    if BLOCKED.search(f"{code} {message}"):
        return RenderErrorKind.CONTENT_MODERATION
    return RenderErrorKind.SERVER_ERROR if OUT_OF_ORDER.search(code or message) else RenderErrorKind.PROVIDER_REJECTED
