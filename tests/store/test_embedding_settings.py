import pytest

from studio.gateways.catalog import load_catalog
from studio.settings import Settings


def test_evidence_is_found_offline_unless_another_profile_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    assert load_catalog().embedding_profile(Settings(database_url="sqlite://").embedding_profile).kind == "mock"
    monkeypatch.setenv("STUDIO_EMBEDDING_PROFILE", "direct")
    assert Settings(database_url="sqlite://").embedding_profile == "direct"
