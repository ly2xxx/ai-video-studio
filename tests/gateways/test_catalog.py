from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from studio.domain import evolve
from studio.gateways.catalog import DEFAULT_CATALOG, ModelChoice, UnknownProfile, load_catalog

VALID = DEFAULT_CATALOG.read_text(encoding="utf-8")


def test_default_catalog_loads() -> None:
    catalog = load_catalog()
    assert [profile.id for profile in catalog.scripting] == ["mock", "direct", "litellm"]
    assert all(catalog.scripting_profile(profile.id) is profile for profile in catalog.scripting)


def test_choices_expose_only_id_and_label() -> None:
    choices = load_catalog().choices()
    assert choices.scripting[0] == ModelChoice(id="mock", label="Offline demo (no model)")
    assert choices.video[0] == ModelChoice(id="mock", label="Offline demo (coloured clips)")
    assert {name for choice in choices.scripting + choices.video for name in choice.model_dump()} == {"id", "label"}


def test_a_run_remembers_what_its_video_model_is_and_costs() -> None:
    config = load_catalog().video_profile("mock").config()
    assert (config.profile, config.provider, config.model) == ("mock", "mock", "mock-video")
    assert (config.resolution, config.cost_per_second_usd) == ("1280x720", Decimal("0.05"))


def test_unknown_profile_raises_lookup_error() -> None:
    with pytest.raises(LookupError, match="no model profile 'other'") as caught:
        load_catalog().scripting_profile("other")
    assert isinstance(caught.value, UnknownProfile)
    assert caught.value.profile_id == "other"


def test_a_run_remembers_what_its_video_model_can_do() -> None:
    config = load_catalog().video_profile("litellm").config()
    assert (config.profile, config.provider, config.model) == ("litellm", "litellm", "studio-video")
    assert config.clip_seconds == (4, 6, 8)


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("id: direct", "id: mock", "same id"),
        ("id: direct", "id: Direct_1", "id"),
        ("id: direct", f"id: {'x' * 31}", "id"),
        ("api_key_env: OPENAI_API_KEY", "api_key: sk-123", "api_key"),
        ("base_url: https://api.openai.com/v1", "base_url: api.openai.com", "base_url"),
        ("clip_seconds: [4, 6, 8]", "clip_seconds: [0]", "clip_seconds"),
        ("prompt_cost_per_1k_usd: 0.00025", "prompt_cost_per_1k_usd: -1", "prompt_cost_per_1k_usd"),
        (VALID, "scripting: []", "scripting"),
        (VALID, "", "ModelCatalog"),
    ],
)
def test_a_mistake_in_the_file_is_refused_when_it_is_read(tmp_path: Path, old: str, new: str, problem: str) -> None:
    file = tmp_path / "catalog.yaml"
    file.write_text(VALID.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError, match=problem):
        load_catalog(file)


def test_a_key_in_the_file_is_not_repeated_in_the_error(tmp_path: Path) -> None:
    file = tmp_path / "catalog.yaml"
    file.write_text(VALID.replace("api_key_env: OPENAI_API_KEY", "api_key: sk-123"), encoding="utf-8")
    with pytest.raises(ValidationError) as caught:
        load_catalog(file)
    assert "sk-123" not in str(caught.value)


def test_a_run_keeps_the_model_it_was_approved_with() -> None:
    catalog = load_catalog()
    approved = catalog.video_profile("litellm").config()
    changed = tuple(evolve(profile, model="dearer") for profile in catalog.video)
    later = evolve(catalog, video=changed)
    assert later.video_profile_of(approved) == catalog.video_profile("litellm")
    with pytest.raises(UnknownProfile):
        later.video_profile_of(evolve(approved, provider="direct"))
