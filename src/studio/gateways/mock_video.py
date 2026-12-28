"""A video provider inside this process. It bills like a real one, and fails when a test or a demo asks it to."""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from studio.domain import RenderErrorKind, RenderFailure
from studio.ffmpeg import FfmpegFailed
from studio.gateways.clip_makers import ClipMaker
from studio.gateways.video import ProviderJob, VideoGatewayError, VideoRequest


@dataclass(frozen=True)
class MockFailure:
    kind: RenderErrorKind
    when: Literal["submit", "answer", "poll"] = "submit"
    """`submit`: no job is made. `answer`: it is made and billed, and the answer gets lost. `poll`: it fails later."""


DEMO_FAILURES: Mapping[str, Sequence[MockFailure]] = {
    "[busy]": (MockFailure(RenderErrorKind.RATE_LIMITED),),
    "[lost]": (MockFailure(RenderErrorKind.TIMEOUT, "answer"),),
    "[blocked]": (MockFailure(RenderErrorKind.CONTENT_MODERATION, "poll"),),
}
"""Write one of these words in a scene's prompt to see how the studio takes it."""

JOB_ID = re.compile(r"mock(?:-fails-(\w+))?-(\d+)-(\d+x\d+)-(.+)")


class MockVideoAdapter:
    def __init__(self, clip_maker: ClipMaker, failures: Mapping[str, Sequence[MockFailure]] = DEMO_FAILURES) -> None:
        """`failures`: for a prompt with this word, what goes wrong on the first, second, … time it is handed in."""
        self.billed: list[str] = []
        """The key of each job that was made, once. This is what a real provider would send an invoice for."""
        self.submitted: Counter[str] = Counter()
        self._clip_maker = clip_maker
        self._failures = failures

    async def submit(self, request: VideoRequest) -> ProviderJob:
        key = request.idempotency_key
        self.submitted[key] += 1
        failure = self._next_failure(request)
        if failure and failure.when == "submit":
            raise VideoGatewayError(_told(failure))
        # The id says all there is to know about the clip, so a job outlives this process.
        fails = f"fails-{failure.kind}-" if failure and failure.when == "poll" else ""
        job = ProviderJob(id=f"mock-{fails}{request.duration_seconds}-{request.resolution}-{key}", state="running")
        if not fails and key not in self.billed:
            self.billed.append(key)
        if failure and failure.when == "answer":
            raise VideoGatewayError(_told(failure), answer_lost=True)
        return job

    async def poll(self, provider_job_id: str) -> ProviderJob:
        kind = known[1] if (known := JOB_ID.fullmatch(provider_job_id)) else RenderErrorKind.PROVIDER_REJECTED
        if kind:
            failure = _told(MockFailure(RenderErrorKind(kind), "poll"))
            return ProviderJob(id=provider_job_id, state="failed", failure=failure)
        return ProviderJob(id=provider_job_id, state="succeeded")

    async def fetch(self, provider_job_id: str, destination: Path) -> None:
        if not (known := JOB_ID.fullmatch(provider_job_id)) or known[1]:
            raise VideoGatewayError(_told(MockFailure(RenderErrorKind.PROVIDER_REJECTED)))
        _, duration, resolution, key = known.groups()
        try:
            await self._clip_maker.make(destination, key, int(duration), resolution)
        except FfmpegFailed as error:
            failure = RenderFailure(
                kind=RenderErrorKind.PROVIDER_REJECTED, message=f"the offline model has no clip: {error}"
            )
            raise VideoGatewayError(failure) from error

    def _next_failure(self, request: VideoRequest) -> MockFailure | None:
        time = self.submitted[request.idempotency_key]
        for word, failures in self._failures.items():
            if word in request.prompt and time <= len(failures):
                return failures[time - 1]
        return None


def _told(failure: MockFailure) -> RenderFailure:
    return RenderFailure(kind=failure.kind, message=f"the offline model was asked to fail: {failure.kind}")
