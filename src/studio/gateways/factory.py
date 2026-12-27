"""From a profile to the gateway that serves it. The only place that reads a model's key."""

from collections.abc import Mapping

from pydantic import SecretStr

from studio.gateways.catalog import MockScripting, OpenAIProfile, ScriptingProfile
from studio.gateways.mock_scripting import MockScriptingGateway
from studio.gateways.openai_client import make_client
from studio.gateways.openai_scripting import OpenAICompatibleScriptingGateway
from studio.gateways.scripting import ScriptingGateway


class MissingKey(LookupError):
    def __init__(self, profile_id: str, variable: str) -> None:
        super().__init__(f"model profile {profile_id!r} needs the environment variable {variable}")
        self.profile_id = profile_id
        self.variable = variable


def make_scripting_gateway(profile: ScriptingProfile, environ: Mapping[str, str]) -> ScriptingGateway:
    if isinstance(profile, MockScripting):
        return MockScriptingGateway()
    return OpenAICompatibleScriptingGateway(make_client(profile.base_url, find_key(profile, environ)), profile)


def find_key(profile: OpenAIProfile, environ: Mapping[str, str]) -> SecretStr:
    # A secret that was made from a file often ends in a newline, which no HTTP header can have.
    if not (key := environ.get(profile.api_key_env, "").strip()):
        raise MissingKey(profile.id, profile.api_key_env)
    return SecretStr(key)
