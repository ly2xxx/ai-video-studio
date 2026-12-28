"""Every setting, read from the environment once. Nothing else in the studio reads environment variables."""

from ipaddress import IPv6Address
from pathlib import Path
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BeforeValidator,
    Field,
    HttpUrl,
    RedisDsn,
    SecretStr,
    StringConstraints,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from studio.gateways.catalog import DEFAULT_CATALOG
from studio.policy.rules import DEFAULT_RULES


def _stripped(token: SecretStr) -> SecretStr:
    """A secret from a file often ends in a newline, which no request can send. An empty one would let everybody in."""
    if not (text := token.get_secret_value().strip()):
        raise ValueError("it is empty: leave it out, or give it a value")
    return SecretStr(text)


def _absent_when_empty(value: object) -> object:
    """Compose and Helm write a value that nobody has given as an empty text."""
    return None if isinstance(value, str) and not value.strip() else value


def _split(names: object) -> object:
    return tuple(names.split()) if isinstance(names, str) else names


def _is_an_address(host: str) -> str:
    if host.startswith("["):
        IPv6Address(host[1:-1])
    return host


HostName = Annotated[
    str,
    StringConstraints(to_lower=True, pattern=r"^([A-Za-z0-9][A-Za-z0-9.-]*|\[[0-9A-Fa-f:.]+\])$"),
    AfterValidator(_is_an_address),
]
"""A name or an address, without a port."""


type Optional[T] = Annotated[T | None, BeforeValidator(_absent_when_empty)]


class Settings(BaseSettings):
    # An error quotes what was read, and that can be a secret.
    model_config = SettingsConfigDict(env_prefix="STUDIO_", frozen=True, hide_input_in_errors=True)

    database_url: SecretStr
    """`postgresql+psycopg://…`, or `sqlite:///…` for tests and a first look."""

    api_token: Annotated[SecretStr, AfterValidator(_stripped)] | None = None
    """When it is set, every request to `/api` must bring it."""
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    allowed_hosts: Annotated[tuple[HostName, ...], NoDecode, BeforeValidator(_split), Field(min_length=1)] = (
        "localhost",
        "127.0.0.1",
        "[::1]",
    )
    """The names by which the API may be reached, with spaces between them. Any other is refused."""

    model_catalog: Path = DEFAULT_CATALOG
    policy_file: Path = DEFAULT_RULES
    embedding_profile: str = "mock"
    """Which of the catalog's embedding profiles finds evidence."""

    redis_url: Optional[RedisDsn] = None
    """Where the work for `python -m studio.worker` waits. Without it, the API does the work itself, and must be
    the only one: two of them would do the same work."""
    worker_grace_seconds: int = 60
    """How long a worker that has to stop may finish what it does."""
    worker_health_port: int = 8081
    ffmpeg: str = "ffmpeg"

    otlp_endpoint: Optional[HttpUrl] = None
    """Where traces go besides the database: the whole address, such as `http://collector:4318/v1/traces`."""

    s3_bucket: Optional[str] = None
    """Without a bucket, files are kept in memory, where no other process finds them."""
    s3_region: Optional[str] = None
    s3_endpoint_url: Optional[HttpUrl] = None
    """Only for a storage that isn't AWS, such as MinIO."""
    s3_public_endpoint_url: Optional[HttpUrl] = None
    """The same storage as a browser reaches it. Used for nothing but links."""
    # There is no setting for AWS keys: boto3 finds them itself, and in the cluster the pod's own role gives them.

    @model_validator(mode="after")
    def _a_worker_finds_everything(self) -> Self:
        if self.redis_url is None:
            return self
        if self.database_url.get_secret_value().startswith("sqlite") or self.s3_bucket is None:
            raise ValueError("with a queue, another process does the work: it needs Postgres and an S3 bucket")
        return self
