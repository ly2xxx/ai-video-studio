"""Files in S3, or in anything that speaks like it, such as MinIO."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from itertools import batched
from pathlib import Path
from typing import TYPE_CHECKING

from boto3.exceptions import Boto3Error
from boto3.session import Session
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from studio.artifacts.base import ArtifactNotFound, ArtifactStoreUnavailable

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

MOST_KEYS_AT_ONCE = 1000  # S3 deletes no more in one request


def make_s3_client(region: str | None, endpoint: str | None, *, patient: bool = True) -> "S3Client":
    """A patient client moves films. One that isn't answers a probe, which must not hold a thread for minutes."""
    session = Session(region_name=region)
    if endpoint is None and session.region_name is None:
        raise ValueError("an S3 bucket on AWS needs its region: links are signed for it")
    config = Config(
        signature_version="s3v4",
        connect_timeout=5 if patient else 2,
        read_timeout=60 if patient else 3,
        retries={"mode": "standard", "total_max_attempts": 3 if patient else 1},
        # AWS links must name the bucket's region in their address, or a browser is sent on and the signature fails.
        # MinIO has no address for each bucket.
        # us-east-1 has an address with its name, like the others, and one without. The page expects the first.
        s3={"addressing_style": "path" if endpoint else "virtual", "us_east_1_regional_endpoint": "regional"},
    )
    return session.client("s3", endpoint_url=endpoint, config=config)


class S3ArtifactStore:
    def __init__(
        self,
        client: "S3Client",
        bucket: str,
        presign_client: "S3Client | None" = None,
        prober: "S3Client | None" = None,
    ) -> None:
        """`presign_client` knows the storage by the address that a browser can reach, when that is another one.
        `prober` asks whether the bucket is there, and doesn't wait long for the answer."""
        self._client = client
        self._bucket = bucket
        self._presign_client = presign_client or client
        self._prober = prober or client

    def put(self, key: str, data: bytes, content_type: str) -> None:
        with self._asking("store", key):
            self._client.put_object(Bucket=self._bucket, Key=key, Body=data, ContentType=content_type)

    def put_file(self, key: str, path: Path, content_type: str) -> None:
        with self._asking("store", key):
            self._client.upload_file(str(path), self._bucket, key, ExtraArgs={"ContentType": content_type})

    def get(self, key: str) -> bytes:
        with self._asking("read", key):
            return self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()

    def download_to(self, key: str, path: Path) -> None:
        with self._asking("read", key):
            self._client.download_file(self._bucket, key, str(path))  # under another name until it is whole

    def exists(self, key: str) -> bool:
        try:
            with self._asking("look for", key):
                self._client.head_object(Bucket=self._bucket, Key=key)
        except ArtifactNotFound:
            return False
        return True

    def list_keys(self, prefix: str) -> list[str]:
        with self._asking("list", prefix):
            pages = self._client.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=prefix)
            return [file["Key"] for page in pages for file in page.get("Contents", ())]

    def delete(self, keys: Iterable[str]) -> None:
        for some in batched(keys, MOST_KEYS_AT_ONCE):
            with self._asking("delete", some[0]):
                answer = self._client.delete_objects(
                    Bucket=self._bucket, Delete={"Objects": [{"Key": key} for key in some], "Quiet": True}
                )
            if errors := answer.get("Errors"):  # S3 answers 200 even when it kept some of them
                raise ArtifactStoreUnavailable(f"can't delete {errors[0]['Key']!r}: {errors[0]['Code']}")

    def presign_get(self, key: str, expires_seconds: int, *, save_as: str | None = None) -> str:
        with self._asking("sign a link to", key):
            where = {"Bucket": self._bucket, "Key": key}
            if save_as:
                where["ResponseContentDisposition"] = f'attachment; filename="{save_as}"'
            return self._presign_client.generate_presigned_url("get_object", Params=where, ExpiresIn=expires_seconds)

    def check(self) -> None:
        with self._asking("find the bucket", self._bucket):
            self._prober.head_bucket(Bucket=self._bucket)

    @contextmanager
    def _asking(self, what: str, name: str) -> Iterator[None]:
        """Turns the library's errors into the studio's. Only the error's code is told, because S3 quotes key ids."""
        try:
            yield
        except (ClientError, Boto3Error) as error:
            code = _code(error)
            if code == "NoSuchKey" or (code == "404" and self._has_bucket()):
                raise ArtifactNotFound(name) from None
            raise ArtifactStoreUnavailable(f"can't {what} {name!r}: {code}") from None
        except BotoCoreError as error:
            raise ArtifactStoreUnavailable(f"can't {what} {name!r}: {type(error).__name__}") from error

    def _has_bucket(self) -> bool:
        """S3 answers a `HEAD` with a bare 404, whether the file is missing or the whole bucket."""
        try:
            self._prober.head_bucket(Bucket=self._bucket)
        except (ClientError, BotoCoreError):
            return False
        return True


def _code(error: Exception) -> str:
    """An upload's refusal comes wrapped in another error, which has the whole message and no code."""
    refusal = error if isinstance(error, ClientError) else error.__context__
    if isinstance(refusal, ClientError):
        return refusal.response.get("Error", {}).get("Code", "unknown")
    return type(error).__name__
