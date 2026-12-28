"""Every video model behind a LiteLLM proxy, which gives all vendors one set of routes and states.

LiteLLM's proxy (1.115) hands no idempotency key on, so an order that is sent twice is made and paid twice. The studio
sends a key all the same, but orders again only when the first order was surely refused. When an answer is lost, a
person decides (`answer_lost`).
"""

from collections.abc import Mapping
from urllib.parse import quote

import httpx2
from pydantic import BaseModel, SecretStr

from studio.domain import Text
from studio.gateways.catalog import LiteLLMVideo
from studio.gateways.http_video import HttpVideoAdapter, VendorJob
from studio.gateways.video import VideoRequest


class _Error(BaseModel):
    code: str | int | None = None
    message: str | None = None


class _Video(BaseModel):
    id: Text
    status: Text
    error: _Error | None = None


class LiteLLMDialect:
    submit_path = "videos"

    def body(self, model: str, request: VideoRequest) -> Mapping[str, object]:
        return {
            "model": model,
            "prompt": request.prompt,
            "seconds": str(request.duration_seconds),
            "size": request.resolution,
        }

    def job_path(self, job_id: str) -> str:
        return f"videos/{quote(job_id, safe='')}"

    def read(self, answer: bytes) -> VendorJob:
        video = _Video.model_validate_json(answer)
        if video.status == "completed":
            return VendorJob(id=video.id, state="succeeded", clip_url=f"{self.job_path(video.id)}/content")
        if video.status not in ("failed", "cancelled"):
            # `queued`, `in_progress`, `processing`, or a word that the next version brings. The job was taken and may
            # be paid already, so its id must not get lost over a word.
            return VendorJob(id=video.id, state="running")
        error = video.error or _Error()
        return VendorJob(id=video.id, state="failed", code=str(error.code or ""), message=error.message or "")


class LiteLLMVideoAdapter(HttpVideoAdapter):
    def __init__(self, http: httpx2.AsyncClient, profile: LiteLLMVideo, key: SecretStr) -> None:
        super().__init__(http, profile, key, LiteLLMDialect())
