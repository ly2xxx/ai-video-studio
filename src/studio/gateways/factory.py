"""From a profile to the gateway that serves it. The only place that reads a model's key."""

from collections.abc import Mapping
from typing import Protocol

import httpx2
from llama_index.core.embeddings import BaseEmbedding
from pydantic import SecretStr

from studio.gateways.catalog import (
    EmbeddingProfile,
    LiteLLMVideo,
    MockEmbedding,
    MockScripting,
    MockVideo,
    ScriptingProfile,
    VideoProfile,
)
from studio.gateways.clip_makers import ClipMaker
from studio.gateways.direct_video import DirectVideoAdapter
from studio.gateways.errors import ModelError
from studio.gateways.litellm_video import LiteLLMVideoAdapter
from studio.gateways.mock_scripting import MockScriptingGateway
from studio.gateways.mock_video import MockVideoAdapter
from studio.gateways.openai_client import make_client
from studio.gateways.openai_scripting import OpenAICompatibleScriptingGateway
from studio.gateways.scripting import ScriptingGateway
from studio.gateways.video import VideoGateway
from studio.rag.embeddings import HashEmbedding, OpenAICompatibleEmbedding


class MissingKey(ModelError):
    def __init__(self, profile_id: str, variable: str) -> None:
        super().__init__(f"model profile {profile_id!r} needs the environment variable {variable}")
        self.profile_id = profile_id
        self.variable = variable


def make_scripting_gateway(profile: ScriptingProfile, environ: Mapping[str, str]) -> ScriptingGateway:
    if isinstance(profile, MockScripting):
        return MockScriptingGateway()
    return OpenAICompatibleScriptingGateway(make_client(profile.base_url, find_key(profile, environ)), profile)


def make_embedding(profile: EmbeddingProfile, environ: Mapping[str, str]) -> BaseEmbedding:
    if isinstance(profile, MockEmbedding):
        return HashEmbedding(dimensions=profile.dimensions)
    return OpenAICompatibleEmbedding(make_client(profile.base_url, find_key(profile, environ)), profile)


def make_video_gateway(
    profile: VideoProfile, environ: Mapping[str, str], http: httpx2.AsyncClient, clip_maker: ClipMaker
) -> VideoGateway:
    if isinstance(profile, MockVideo):
        return MockVideoAdapter(clip_maker)
    if isinstance(profile, LiteLLMVideo):
        return LiteLLMVideoAdapter(http, profile, find_key(profile, environ))
    return DirectVideoAdapter(http, profile, find_key(profile, environ))


class NeedsKey(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def api_key_env(self) -> str: ...


def find_key(profile: NeedsKey, environ: Mapping[str, str]) -> SecretStr:
    # A secret that was made from a file often ends in a newline, which no HTTP header can have.
    if not (key := environ.get(profile.api_key_env, "").strip()):
        raise MissingKey(profile.id, profile.api_key_env)
    return SecretStr(key)
