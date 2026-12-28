"""Who may ask, and who is asking."""

import logging
import re
import secrets
from collections.abc import Iterable
from http import HTTPStatus
from typing import Annotated
from urllib.parse import unquote

from fastapi import Depends, Header
from fastapi.security import HTTPBearer
from pydantic import SecretStr, TypeAdapter, ValidationError
from starlette.types import ASGIApp, Receive, Scope, Send

from studio.api.errors import Refusal, answer_with
from studio.domain import Text

log = logging.getLogger(__name__)

NAME: TypeAdapter[str] = TypeAdapter(Text)
LONGEST_NAME = 100
HEALTH_PATHS = frozenset({"/healthz", "/readyz"})
describe_token = HTTPBearer(auto_error=False, description="Needed when the studio has STUDIO_API_TOKEN.")
"""It only puts the token into the API's description. `TokenCheck` asks for it."""


class TokenCheck:
    """Asks for the token before a request's body is read, so that a stranger can't keep the studio busy with one."""

    def __init__(self, app: ASGIApp, expected: SecretStr | None) -> None:
        self._app = app
        self._expected = None if expected is None else expected.get_secret_value().encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"].startswith("/api") and not self._may_enter(scope):
            answer = answer_with(HTTPStatus.UNAUTHORIZED, "unauthorized", "this studio needs its token")
            answer.headers["WWW-Authenticate"] = "Bearer"
            await answer(scope, receive, send)
            return
        await self._app(scope, receive, send)

    def _may_enter(self, scope: Scope) -> bool:
        if self._expected is None:
            return True
        scheme, _, token = dict(scope["headers"]).get(b"authorization", b"").partition(b" ")
        return scheme.lower() == b"bearer" and secrets.compare_digest(token.strip(), self._expected)


class KnownHostsOnly:
    """Refuses a request for a name that isn't the studio's. A website can point its own name at a studio on somebody's
    computer; the browser then takes the two for one, and `OwnPagesOnly` sees nothing wrong."""

    def __init__(self, app: ASGIApp, hosts: Iterable[str]) -> None:
        self._app = app
        self._hosts = frozenset(_without_port(host) for host in hosts)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Kubernetes asks after the pod's health by its address. The answer says nothing about anybody's films.
        if scope["type"] == "http" and scope["path"] not in HEALTH_PATHS:
            named = [value.decode("latin-1") for name, value in scope["headers"] if name == b"host"]
            if len(named) != 1 or _without_port(named[0]) not in self._hosts:
                log.warning("unknown host %r", ", ".join(named)[:100])
                answer = answer_with(HTTPStatus.MISDIRECTED_REQUEST, "unknown_host", "unknown host")
                await answer(scope, receive, send)
                return
        await self._app(scope, receive, send)


def _without_port(host: str) -> str:
    return re.sub(r":[0-9]*$", "", host.strip()).removesuffix(".").lower()


class OwnPagesOnly:
    """Refuses what a browser sends for another website. Without it, any page that somebody opens could start films in
    their studio, because a studio on their own computer often has no token. Other programs don't send this header."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"].startswith("/api"):
            sender = dict(scope["headers"]).get(b"sec-fetch-site", b"none")
            if sender not in (b"same-origin", b"none"):
                answer = answer_with(HTTPStatus.FORBIDDEN, "other_website", "another website can't use this studio")
                await answer(scope, receive, send)
                return
        await self._app(scope, receive, send)


def read_actor(x_studio_actor: Annotated[str, Header(description="Your name, percent-encoded.")] = "operator") -> str:
    """The name for the audit trail. It is taken on trust: the token says who may ask, not who it is."""
    try:
        name = NAME.validate_python(unquote(x_studio_actor))
    except ValidationError:
        name = ""
    if not 0 < len(name) <= LONGEST_NAME:
        message = f"a name has 1 to {LONGEST_NAME} characters"
        raise Refusal(HTTPStatus.UNPROCESSABLE_ENTITY, "invalid_request", message, field="X-Studio-Actor")
    return name


Actor = Annotated[str, Depends(read_actor)]
