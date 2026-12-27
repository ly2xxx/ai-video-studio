"""Every setting, read from the environment once. Nothing else in the studio reads environment variables."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="STUDIO_", frozen=True)

    database_url: SecretStr
    """`postgresql+psycopg://…`, or `sqlite:///…` for tests and a first look."""

    embedding_profile: str = "mock"
    """Which of the catalog's embedding profiles finds evidence."""
