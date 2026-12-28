"""The models people can choose, from a file. The browser sees their names and nothing about how they are reached."""

from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Literal, Protocol

import yaml
from pydantic import AfterValidator, ConfigDict, Field, HttpUrl, StringConstraints

from studio.domain import DomainModel, Text, UsdAmount, VideoModelConfig, evolve

DEFAULT_CATALOG = Path(__file__).with_name("catalog.yaml")

ProfileId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,30}$")]
Dimensions = Annotated[int, Field(ge=1, le=2000)]
"""How many numbers stand for one text. An index in pgvector takes no more than 2,000."""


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


class MockEmbedding(DomainModel):
    kind: Literal["mock"]
    id: ProfileId
    dimensions: Dimensions


class OpenAIEmbedding(OpenAIProfile):
    dimensions: Dimensions


EmbeddingProfile = Annotated[MockEmbedding | OpenAIEmbedding, Field(discriminator="kind")]


class AnyVideo(DomainModel):
    kind: str
    id: ProfileId
    label: Text
    model: Text
    resolution: Annotated[str, Field(pattern=r"^[1-9][0-9]*x[1-9][0-9]*$")]
    cost_per_second_usd: UsdAmount
    clip_seconds: tuple[Annotated[int, Field(ge=1)], ...] = ()
    keeps_idempotency_key: bool = False
    """Say yes only when the provider promises it: then an order whose answer is lost is sent again."""

    def config(self) -> VideoModelConfig:
        """What a run remembers of it, so that a later change of the catalog changes no run."""
        return VideoModelConfig(
            profile=self.id,
            provider=self.kind,
            model=self.model,
            resolution=self.resolution,
            cost_per_second_usd=self.cost_per_second_usd,
            clip_seconds=self.clip_seconds,
            keeps_idempotency_key=self.keeps_idempotency_key,
        )


class MockVideo(AnyVideo):
    kind: Literal["mock"]


class HttpVideo(AnyVideo):
    base_url: HttpUrl
    api_key_env: Text


class LiteLLMVideo(HttpVideo):
    kind: Literal["litellm"]


class DirectVideo(HttpVideo):
    """A vendor's own address. `dialect` says how this vendor wants to be asked."""

    kind: Literal["direct"]
    dialect: Literal["generic"]


VideoProfile = Annotated[MockVideo | LiteLLMVideo | DirectVideo, Field(discriminator="kind")]


class ModelChoice(DomainModel):
    """What the browser is told about a profile."""

    id: Text
    label: Text


class ModelChoices(DomainModel):
    scripting: tuple[ModelChoice, ...]
    video: tuple[ModelChoice, ...]


class HasId(Protocol):
    @property
    def id(self) -> str: ...


class HasLabel(HasId, Protocol):
    @property
    def label(self) -> str: ...


def _ids_differ[Profile: HasId](profiles: tuple[Profile, ...]) -> tuple[Profile, ...]:
    if len({profile.id for profile in profiles}) < len(profiles):
        raise ValueError("two profiles have the same id")
    return profiles


def _find[Profile: HasId](profiles: tuple[Profile, ...], profile_id: str) -> Profile:
    for profile in profiles:
        if profile.id == profile_id:
            return profile
    raise UnknownProfile(profile_id)


def _choices(profiles: Iterable[HasLabel]) -> tuple[ModelChoice, ...]:
    return tuple(ModelChoice(id=profile.id, label=profile.label) for profile in profiles)


class ModelCatalog(DomainModel):
    # Somebody may write a key into the file by mistake. An error must not repeat it.
    model_config = ConfigDict(hide_input_in_errors=True)

    scripting: Annotated[tuple[ScriptingProfile, ...], Field(min_length=1), AfterValidator(_ids_differ)]
    embedding: Annotated[tuple[EmbeddingProfile, ...], Field(min_length=1), AfterValidator(_ids_differ)]
    video: Annotated[tuple[VideoProfile, ...], Field(min_length=1), AfterValidator(_ids_differ)]

    def scripting_profile(self, profile_id: str) -> ScriptingProfile:
        return _find(self.scripting, profile_id)

    def embedding_profile(self, profile_id: str) -> EmbeddingProfile:
        return _find(self.embedding, profile_id)

    def video_profile(self, profile_id: str) -> VideoProfile:
        return _find(self.video, profile_id)

    def video_profile_of(self, chosen: VideoModelConfig) -> VideoProfile:
        """The way to the model that a run was approved with, even if the profile has another model by now."""
        profile = self.video_profile(chosen.profile)
        if profile.kind != chosen.provider:
            raise UnknownProfile(chosen.profile)
        return evolve(profile, model=chosen.model)

    def choices(self) -> ModelChoices:
        return ModelChoices(scripting=_choices(self.scripting), video=_choices(self.video))


def load_catalog(path: Path = DEFAULT_CATALOG) -> ModelCatalog:
    return ModelCatalog.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
