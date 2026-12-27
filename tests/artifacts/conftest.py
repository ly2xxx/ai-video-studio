from collections.abc import Iterator
from typing import TYPE_CHECKING

import pytest
from moto import mock_aws

from studio.artifacts import ArtifactStore, InMemoryArtifactStore
from studio.artifacts.s3 import S3ArtifactStore, make_s3_client

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

BUCKET = "studio"


@pytest.fixture
def s3() -> Iterator["S3Client"]:
    """An S3 inside this process, with the studio's bucket."""
    with mock_aws():
        client = make_s3_client("us-east-1", None)
        client.create_bucket(Bucket=BUCKET)
        yield client


@pytest.fixture(params=["memory", "s3"])
def artifacts(request: pytest.FixtureRequest) -> ArtifactStore:
    if request.param == "memory":
        return InMemoryArtifactStore()
    return S3ArtifactStore(request.getfixturevalue("s3"), BUCKET)
