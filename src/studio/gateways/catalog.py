"""The models people can choose, from a file. The browser sees their names and nothing about how they are reached."""

from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import ConfigDict, Field, HttpUrl, StringConstraints, model_validator

from studio.domain import DomainModel, Text, UsdAmount

DEFAULT_CATALOG = Path(__file__).with_name("catalog.yaml")

ProfileId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,30}$")]


class UnknownProfile(LookupError):
    def __init__(self, profile_id: str) -> None:
        super().__init__(f"there is no model profile {profile_id!r}")
        self.profile_id = profile_id


class OpenAIProfile(DomainModel):
    """Any address that speaks OpenAI's API: a provider's own, or a LiteLLM proxy."""

    kind: Literal["openai"]
    id: ProfileId
    label: Text
    base_url: HttpUrl
    model: Text
    api_key_env: Text


class MockScripting(DomainModel):
    kind: Literal["mock"]
    id: ProfileId
    label: Text


class OpenAIScripting(OpenAIProfile):
    prompt_cost_per_1k_usd: UsdAmount
    completion_cost_per_1k_usd: UsdAmount


ScriptingProfile = Annotated[MockScripting | OpenAIScripting, Field(discriminator="kind")]


class ModelChoice(DomainModel):
    """What the browser is told about a profile."""

    id: Text
    label: Text


class ModelCatalog(DomainModel):
    # Somebody may write a key into the file by mistake. An error must not repeat it.
    model_config = ConfigDict(hide_input_in_errors=True)

    scripting: Annotated[tuple[ScriptingProfile, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _ids_differ(self) -> Self:
        if len({profile.id for profile in self.scripting}) < len(self.scripting):
            raise ValueError("two scripting profiles have the same id")
        return self

    def scripting_profile(self, profile_id: str) -> ScriptingProfile:
        for profile in self.scripting:
            if profile.id == profile_id:
                return profile
        raise UnknownProfile(profile_id)

    def scripting_choices(self) -> tuple[ModelChoice, ...]:
        return tuple(ModelChoice(id=profile.id, label=profile.label) for profile in self.scripting)


def load_catalog(path: Path = DEFAULT_CATALOG) -> ModelCatalog:
    return ModelCatalog.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
