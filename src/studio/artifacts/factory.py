"""Which storage the settings ask for."""

import logging
from typing import TYPE_CHECKING

from pydantic import HttpUrl

from studio.artifacts.base import ArtifactStore
from studio.artifacts.memory import InMemoryArtifactStore
from studio.artifacts.s3 import S3ArtifactStore, make_s3_client
from studio.settings import Settings

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

log = logging.getLogger(__name__)


def make_artifact_store(settings: Settings) -> ArtifactStore:
    if settings.s3_bucket is None:
        log.warning("STUDIO_S3_BUCKET is not set: files are kept in memory, and lost when this process ends")
        return InMemoryArtifactStore()

    def client(endpoint: HttpUrl | None, *, patient: bool = True) -> "S3Client":
        return make_s3_client(settings.s3_region, None if endpoint is None else str(endpoint), patient=patient)

    inside, public = settings.s3_endpoint_url, settings.s3_public_endpoint_url
    return S3ArtifactStore(
        client(inside), settings.s3_bucket, client(public) if public else None, client(inside, patient=False)
    )
