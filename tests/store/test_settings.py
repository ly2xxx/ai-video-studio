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


def test_allowed_hosts_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STUDIO_ALLOWED_HOSTS", raising=False)
    assert Settings(database_url="sqlite://").allowed_hosts == ("localhost", "127.0.0.1", "[::1]")


def test_allowed_hosts_space_separated_lowercase_without_ports(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STUDIO_ALLOWED_HOSTS", " Example.COM [::1]  127.0.0.1 ")
    assert Settings(database_url="sqlite://").allowed_hosts == ("example.com", "[::1]", "127.0.0.1")


@pytest.mark.parametrize(
    "names", ["", " ", "localhost:8000", "[::1]:8000", "[:::]", "http://localhost", "*", "a/b", "."]
)
def test_invalid_allowed_hosts_refused_at_start(monkeypatch: pytest.MonkeyPatch, names: str) -> None:
    monkeypatch.setenv("STUDIO_ALLOWED_HOSTS", names)
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite://")
