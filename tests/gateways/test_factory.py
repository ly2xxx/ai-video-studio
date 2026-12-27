import httpx2
import pytest

from studio.gateways.catalog import DirectVideo, OpenAIScripting, load_catalog
from studio.gateways.clip_makers import BytesClipMaker
from studio.gateways.direct_video import DirectVideoAdapter
from studio.gateways.factory import MissingKey, find_key, make_scripting_gateway, make_video_gateway
from studio.gateways.litellm_video import LiteLLMVideoAdapter
from studio.gateways.mock_scripting import MockScriptingGateway
from studio.gateways.mock_video import MockVideoAdapter
from studio.gateways.openai_scripting import OpenAICompatibleScriptingGateway

CATALOG = load_catalog()


def test_the_demo_needs_no_key() -> None:
    assert isinstance(make_scripting_gateway(CATALOG.scripting_profile("mock"), {}), MockScriptingGateway)


@pytest.mark.parametrize(("profile_id", "variable"), [("direct", "OPENAI_API_KEY"), ("litellm", "LITELLM_API_KEY")])
def test_a_model_needs_the_key_its_profile_names(profile_id: str, variable: str) -> None:
    profile = CATALOG.scripting_profile(profile_id)
    assert isinstance(make_scripting_gateway(profile, {variable: "k"}), OpenAICompatibleScriptingGateway)
    for environ in ({}, {variable: ""}, {variable: " \n"}):
        with pytest.raises(MissingKey, match=f"'{profile_id}' needs the environment variable {variable}") as caught:
            make_scripting_gateway(profile, environ)
        assert (caught.value.profile_id, caught.value.variable) == (profile_id, variable)


def test_a_key_is_read_without_the_space_around_it() -> None:
    profile = CATALOG.scripting_profile("direct")
    assert isinstance(profile, OpenAIScripting)
    key = find_key(profile, {"OPENAI_API_KEY": "secret-value\n"})
    assert key.get_secret_value() == "secret-value"
    assert "secret-value" not in f"{key} {key!r}"


def test_each_kind_of_video_profile_has_its_adapter() -> None:
    http, clips = httpx2.AsyncClient(), BytesClipMaker()
    proxy = CATALOG.video_profile("litellm")
    vendor = DirectVideo.model_validate(proxy.model_dump() | {"id": "vendor", "kind": "direct", "dialect": "generic"})
    keys = {"LITELLM_API_KEY": "k"}
    assert isinstance(make_video_gateway(CATALOG.video_profile("mock"), {}, http, clips), MockVideoAdapter)
    assert isinstance(make_video_gateway(proxy, keys, http, clips), LiteLLMVideoAdapter)
    assert isinstance(make_video_gateway(vendor, keys, http, clips), DirectVideoAdapter)
    with pytest.raises(MissingKey, match="'vendor' needs the environment variable LITELLM_API_KEY"):
        make_video_gateway(vendor, {}, http, clips)
