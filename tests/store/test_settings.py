import pytest
from pydantic import ValidationError

from studio.settings import Settings


def test_the_database_comes_from_the_environment_and_stays_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STUDIO_DATABASE_URL", "postgresql+psycopg://studio:hush@db/studio")
    settings = Settings()
    assert settings.database_url.get_secret_value().endswith("hush@db/studio")
    assert "hush" not in f"{settings} {settings!r} {settings.model_dump_json()}"


def test_the_studio_does_not_start_without_a_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STUDIO_DATABASE_URL", raising=False)
    with pytest.raises(ValidationError, match="database_url"):
        Settings()
