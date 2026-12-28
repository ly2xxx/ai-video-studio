"""Video providers behind HTTP. What differs between them is a dialect; the rest is here once."""

import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import urljoin, urlsplit

import httpx2
from pydantic import BaseModel, SecretStr, ValidationError

from studio.domain import RenderErrorKind, RenderFailure, Text
from studio.gateways.catalog import HttpVideo
from studio.gateways.video import ProviderJob, VideoGatewayError, VideoRequest
from studio.gateways.video_errors import failure_kind, refusal_kind

TIMEOUT = httpx2.Timeout(60, connect=10)
MOST_REDIRECTS = 5


class VendorJob(BaseModel):
    """A vendor's answer about a job, in the studio's words."""

    id: Text
    state: Literal["running", "succeeded", "failed"]
    code: str = ""
    message: str = ""
    clip_url: str = ""


class VideoDialect(Protocol):
    """How one vendor is spoken to. Paths are relative to the profile's `base_url`."""

    submit_path: str

    def body(self, model: str, request: VideoRequest) -> Mapping[str, object]: ...

    def job_path(self, job_id: str) -> str: ...

    def read(self, answer: bytes) -> VendorJob:
        """Raises `ValidationError` for an answer that isn't about a job."""
        ...


class HttpVideoAdapter:
    """It never tries again by itself: the worker does, under the same key, and writes it down."""

    def __init__(self, http: httpx2.AsyncClient, profile: HttpVideo, key: SecretStr, dialect: VideoDialect) -> None:
        self._http = http
        self._name = profile.id
        self._model = profile.model
        self._base = str(profile.base_url).rstrip("/") + "/"
        self._key = key
        self._dialect = dialect

    async def submit(self, request: VideoRequest) -> ProviderJob:
        body, headers = self._dialect.body(self._model, request), {"Idempotency-Key": request.idempotency_key}
        return self._job(await self._ask("POST", self._dialect.submit_path, json=body, headers=headers))

    async def poll(self, provider_job_id: str) -> ProviderJob:
        return self._job(await self._ask("GET", self._dialect.job_path(provider_job_id)))

    async def fetch(self, provider_job_id: str, destination: Path) -> None:
        job = await self._ask("GET", self._dialect.job_path(provider_job_id))
        if failure := self._job(job).failure:
            raise VideoGatewayError(failure)
        if job.state != "succeeded" or not job.clip_url:
            raise self._error(RenderErrorKind.SERVER_ERROR, "has no clip for a finished job")
        half = destination.with_name(destination.name + ".part")
        try:
            await self._download(job.clip_url, half)
            half.replace(destination)
        finally:
            half.unlink(missing_ok=True)

    async def _download(self, address: str, destination: Path) -> None:
        """Every address on the way is checked by itself, and only our own provider gets the key."""
        url = self._base
        for _ in range(MOST_REDIRECTS + 1):
            url, ours = self._checked(url, address)
            with self._asking():
                async with self._http.stream(
                    "GET", url, headers=self._authorization() if ours else {}, timeout=TIMEOUT, follow_redirects=False
                ) as answer:
                    if answer.has_redirect_location:
                        address = answer.headers["Location"]
                        continue
                    if answer.status_code != 200:
                        raise self._refusal(answer.status_code, await answer.aread())
                    with destination.open("wb") as file:
                        async for part in answer.aiter_bytes():
                            file.write(part)
                    return
        raise self._error(RenderErrorKind.PROVIDER_REJECTED, "sends its clip's reader round in circles")

    def _checked(self, base: str, address: str) -> tuple[str, bool]:
        """The whole address, and whether it is the provider's own."""
        try:
            url = urljoin(base, address)
            ours, safe = _origin(url) == _origin(self._base), urlsplit(url).scheme == "https"
        except ValueError:
            ours = safe = False
        if not ours and not safe:
            raise self._error(RenderErrorKind.PROVIDER_REJECTED, "offers its clip at an address that isn't safe")
        return url, ours

    async def _ask(self, method: str, path: str, headers: Mapping[str, str] | None = None, **sent: Any) -> VendorJob:
        with self._asking():
            answer = await self._http.request(
                method,
                urljoin(self._base, path),
                headers=self._authorization() | dict(headers or {}),
                timeout=TIMEOUT,
                **sent,
            )
        if not answer.is_success:
            raise self._refusal(answer.status_code, answer.content)
        try:
            return self._dialect.read(answer.content)
        except ValidationError:
            raise self._error(RenderErrorKind.SERVER_ERROR, "did not answer with a job", lost=True) from None

    def _job(self, job: VendorJob) -> ProviderJob:
        if job.state != "failed":
            return ProviderJob(id=job.id, state=job.state)
        failure = RenderFailure(
            kind=failure_kind(job.code, job.message),
            message=self._told(f"could not make the clip{_shown(job.code)}"),
        )
        return ProviderJob(id=job.id, state="failed", failure=failure)

    @contextmanager
    def _asking(self) -> Iterator[None]:
        """The library's errors can quote the address, so they are left out of ours."""
        try:
            yield
        except (httpx2.ConnectTimeout, httpx2.PoolTimeout):  # nothing was sent yet
            raise self._error(RenderErrorKind.TIMEOUT, "did not answer in time") from None
        except httpx2.TimeoutException:
            raise self._error(RenderErrorKind.TIMEOUT, "did not answer in time", lost=True) from None
        except httpx2.ConnectError:
            raise self._error(RenderErrorKind.TIMEOUT, "can't be reached") from None
        except httpx2.TransportError:
            raise self._error(RenderErrorKind.TIMEOUT, "can't be reached", lost=True) from None
        except httpx2.RequestError:
            raise self._error(RenderErrorKind.SERVER_ERROR, "sent an answer that can't be read", lost=True) from None
        except httpx2.InvalidURL:
            raise self._error(RenderErrorKind.PROVIDER_REJECTED, "has an address that can't be asked") from None

    def _refusal(self, status: int, body: bytes) -> VideoGatewayError:
        words = body[:10_000].decode(errors="replace")
        code = re.search(r'"(?:code|type)"\s*:\s*"([^"]*[^"\d][^"]*)"', words)
        told = f"answered {status}{_shown(code[1]) if code else ''}"
        # A proxy says 408 or 5xx, too, when only the vendor's answer didn't come.
        return self._error(refusal_kind(status, words), told, lost=status == 408 or status >= 500)

    def _error(self, kind: RenderErrorKind, told: str, *, lost: bool = False) -> VideoGatewayError:
        return VideoGatewayError(RenderFailure(kind=kind, message=self._told(told)), answer_lost=lost)

    def _told(self, words: str) -> str:
        """A vendor could repeat the key even in its code."""
        return f"{self._name} {words}".replace(self._key.get_secret_value(), "[key]")

    def _authorization(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key.get_secret_value()}"}


def _shown(code: str) -> str:
    """A vendor's code helps whoever has to mend the prompt. Its sentences may quote the key, so they aren't shown."""
    return f" ({code})" if re.fullmatch(r"[A-Za-z][\w.-]{1,59}", code) else ""


def _origin(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    return parts.scheme, parts.netloc
