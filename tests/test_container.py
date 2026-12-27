"""The parts of the studio, put together from its settings."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from studio.container import Container, open_container
from studio.domain import FilmRun, RunStatus
from studio.gateways.catalog import DEFAULT_CATALOG
from studio.graph.service import NewRun, SourceFile
from studio.policy.rules import DEFAULT_RULES
from studio.settings import Settings
from studio.worker.inline import InlineDispatcher
from studio.worker.local import connected


def start(container: Container) -> FilmRun:
    video_model = container.catalog.video_profile("mock").config()
    request = NewRun(brief="How does a snail cross the road?", script_model="mock", video_model=video_model)
    source = SourceFile(name="snails.md", data=b"A snail crosses the road slowly.")
    return container.service.start(request, [source], actor="mara")


def test_a_studio_works_with_nothing_but_a_database_file(tmp_path: Path) -> None:
    dispatcher = InlineDispatcher()
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'studio.db'}")
    with open_container(settings, {}, dispatcher) as container, connected(container, dispatcher):
        for check in container.checks.values():
            check()
        run = start(container)
        assert run.status is RunStatus.CREATED
        dispatcher.drain()
        assert container.store.get_run(run.id).status is RunStatus.AWAITING_APPROVAL
    with open_container(settings, {}, dispatcher) as container, connected(container, dispatcher):
        assert container.store.get_run(run.id).status is RunStatus.AWAITING_APPROVAL


def test_a_studio_can_have_its_own_models_and_rules(tmp_path: Path) -> None:
    catalog, rules = tmp_path / "catalog.yaml", tmp_path / "rules.yaml"
    catalog.write_text(
        DEFAULT_CATALOG.read_text("utf-8").replace("cost_per_second_usd: 0.05", "cost_per_second_usd: 9")
    )
    rules.write_text(DEFAULT_RULES.read_text("utf-8").replace("max_scenes: 12", "max_scenes: 1"))
    dispatcher = InlineDispatcher()
    settings = Settings(database_url="sqlite://", model_catalog=catalog, policy_file=rules)
    with open_container(settings, {}, dispatcher) as container, connected(container, dispatcher):
        assert container.catalog.video_profile("mock").config().cost_per_second_usd == 9
        run = start(container)
        dispatcher.drain()
        policy = container.store.latest_policy(run.id)
        assert policy is not None
        assert {violation.rule for violation in policy.violations} == {"max_scenes", "max_render_cost"}


@pytest.mark.parametrize("empty", ["", " \n"])
def test_a_studio_with_an_empty_token_does_not_start(monkeypatch: pytest.MonkeyPatch, empty: str) -> None:
    monkeypatch.setenv("STUDIO_DATABASE_URL", "sqlite://")
    monkeypatch.setenv("STUDIO_API_TOKEN", empty)
    with pytest.raises(ValidationError, match="it is empty"):
        Settings()


def test_an_error_in_the_settings_does_not_tell_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STUDIO_DATABASE_URL", raising=False)
    monkeypatch.setenv("STUDIO_API_TOKEN", "open-sesame")
    with pytest.raises(ValidationError, match="database_url") as raised:
        Settings()
    assert "open-sesame" not in str(raised.value)


def test_the_token_comes_from_the_environment_and_is_not_shown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STUDIO_DATABASE_URL", "sqlite://")
    monkeypatch.delenv("STUDIO_API_TOKEN", raising=False)
    assert Settings().api_token is None
    monkeypatch.setenv("STUDIO_API_TOKEN", "open-sesame\n")
    token = Settings().api_token
    assert token is not None
    assert token.get_secret_value() == "open-sesame"
    assert "open-sesame" not in repr(Settings())
