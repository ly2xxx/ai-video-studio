"""What the studio knows about models that make video: hand in, ask how it goes, fetch."""

from pathlib import Path
from typing import Annotated, Literal, Protocol, Self

from pydantic import Field, model_validator

from studio.domain import DomainModel, RenderFailure, Text


class VideoRequest(DomainModel):
    idempotency_key: Text
    """The name of the paid work. A provider that keeps keys does it, and bills it, once."""
    prompt: Text
    duration_seconds: Annotated[int, Field(ge=1)]
    resolution: Text


class ProviderJob(DomainModel):
    id: Text
    state: Literal["running", "succeeded", "failed"]
    failure: RenderFailure | None = None

    @model_validator(mode="after")
    def _a_failed_job_says_why(self) -> Self:
        if (self.state == "failed") != (self.failure is not None):
            raise ValueError("a job has a failure exactly when it failed")
        return self


class VideoGatewayError(Exception):
    """A call that didn't work. The next try must use the same key."""

    def __init__(self, failure: RenderFailure, *, answer_lost: bool = False) -> None:
        """`answer_lost`: the call may have reached the provider, and nobody knows what it did with it."""
        super().__init__(failure.message)
        self.failure = failure
        self.answer_lost = answer_lost


class VideoGateway(Protocol):
    async def submit(self, request: VideoRequest) -> ProviderJob: ...

    async def poll(self, provider_job_id: str) -> ProviderJob: ...

    async def fetch(self, provider_job_id: str, destination: Path) -> None:
        """Only for a job that succeeded. When it fails, there is no half of a clip at `destination`."""
        ...
