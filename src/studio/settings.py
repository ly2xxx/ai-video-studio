"""Every setting, read from the environment once. Nothing else in the studio reads environment variables."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from studio.gateways.catalog import DEFAULT_CATALOG
from studio.policy.rules import DEFAULT_RULES


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="STUDIO_", frozen=True)

    database_url: SecretStr
    """`postgresql+psycopg://…`, or `sqlite:///…` for tests and a first look."""

    api_token: SecretStr | None = None
    """When it is set, every request to `/api` must bring it."""
    api_host: str = "127.0.0.1"
    api_port: int = 8000

    model_catalog: Path = DEFAULT_CATALOG
    policy_file: Path = DEFAULT_RULES
    embedding_profile: str = "mock"
    """Which of the catalog's embedding profiles finds evidence."""
