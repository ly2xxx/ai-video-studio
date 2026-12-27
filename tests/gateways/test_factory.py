import pytest

from studio.gateways.catalog import OpenAIScripting, load_catalog
from studio.gateways.factory import MissingKey, find_key, make_scripting_gateway
from studio.gateways.mock_scripting import MockScriptingGateway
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
