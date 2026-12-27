"""Make the bucket when it is missing: `python -m studio.artifacts.ensure_bucket`. On AWS, Terraform makes it."""

from typing import TYPE_CHECKING

from studio.artifacts.s3 import make_s3_client
from studio.settings import Settings

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


def ensure_bucket(client: "S3Client", bucket: str) -> bool:
    """Whether it was made now. Two that run at once both succeed."""
    if any(found["Name"] == bucket for found in client.list_buckets()["Buckets"]):
        return False
    try:
        client.create_bucket(Bucket=bucket)
    except client.exceptions.BucketAlreadyOwnedByYou:
        return False
    return True


def main() -> None:
    settings = Settings()
    if settings.s3_bucket is None or settings.s3_endpoint_url is None:
        raise SystemExit("set STUDIO_S3_BUCKET and STUDIO_S3_ENDPOINT_URL; on AWS, Terraform makes the bucket")
    made = ensure_bucket(make_s3_client(settings.s3_region, str(settings.s3_endpoint_url)), settings.s3_bucket)
    print(f"bucket {settings.s3_bucket}: {'made' if made else 'was there'}")  # noqa: T201


if __name__ == "__main__":
    main()
