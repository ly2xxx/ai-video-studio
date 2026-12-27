"""A vendor's own API. A new vendor is a new dialect: a class here, and its name in the catalog's `DirectVideo`."""

from collections.abc import Mapping
from typing import Literal
from urllib.parse import quote

import httpx2
from pydantic import BaseModel, SecretStr

from studio.domain import Text
from studio.gateways.catalog import DirectVideo
from studio.gateways.http_video import HttpVideoAdapter, VendorJob, VideoDialect
from studio.gateways.video import VideoRequest


class _Job(BaseModel):
    id: Text
    status: Literal["queued", "running", "succeeded", "failed"]
    error_code: str | None = None
    error_message: str | None = None
    video_url: str | None = None


class GenericJsonDialect:
    """An example: `POST jobs`, `GET jobs/<id>`, and the clip at the address that the finished job names."""

    submit_path = "jobs"

    def body(self, model: str, request: VideoRequest) -> Mapping[str, object]:
        width, height = request.resolution.split("x")
        return {
            "model": model,
            "prompt": request.prompt,
            "duration": request.duration_seconds,
            "width": int(width),
            "height": int(height),
        }

    def job_path(self, job_id: str) -> str:
        return f"jobs/{quote(job_id, safe='')}"

    def read(self, answer: bytes) -> VendorJob:
        job = _Job.model_validate_json(answer)
        state = "running" if job.status == "queued" else job.status
        return VendorJob(
            id=job.id,
            state=state,
            code=job.error_code or "",
            message=job.error_message or "",
            clip_url=job.video_url or "",
        )


DIALECTS: Mapping[str, VideoDialect] = {"generic": GenericJsonDialect()}


class DirectVideoAdapter(HttpVideoAdapter):
    def __init__(self, http: httpx2.AsyncClient, profile: DirectVideo, key: SecretStr) -> None:
        super().__init__(http, profile, key, DIALECTS[profile.dialect])
