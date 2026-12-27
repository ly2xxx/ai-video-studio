"""Every setting, read from the environment once. Nothing else in the studio reads environment variables."""

from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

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

    model_catalog: Path = DEFAULT_CATALOG
    policy_file: Path = DEFAULT_RULES
    embedding_profile: str = "mock"
    """Which of the catalog's embedding profiles finds evidence."""

    s3_bucket: Optional[str] = None
    """Without a bucket, files are kept in memory, where no other process finds them."""
    s3_region: Optional[str] = None
    s3_endpoint_url: Optional[HttpUrl] = None
    """Only for a storage that isn't AWS, such as MinIO."""
    s3_public_endpoint_url: Optional[HttpUrl] = None
    """The same storage as a browser reaches it. Used for nothing but links."""
    # There is no setting for AWS keys: boto3 finds them itself, and in the cluster the pod's own role gives them.
