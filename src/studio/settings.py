"""Every setting, read from the environment once. Nothing else in the studio reads environment variables."""

from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from studio.gateways.catalog import DEFAULT_CATALOG
from studio.policy.rules import DEFAULT_RULES


def _stripped(token: SecretStr) -> SecretStr:
    """A secret from a file often ends in a newline, which no request can send. An empty one would let everybody in."""
    if not (text := token.get_secret_value().strip()):
        raise ValueError("it is empty: leave it out, or give it a value")
    return SecretStr(text)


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
