from decimal import Decimal

import httpx2
import pytest
from pydantic import HttpUrl

from studio.domain import ModelUsage
from studio.gateways.catalog import OpenAIScripting
from studio.gateways.errors import ModelRefused, ModelUnavailable, ScriptRejected
from studio.gateways.openai_scripting import OpenAICompatibleScriptingGateway
from tests.builders import make_draft, make_evidence, make_scene, make_script_request
from tests.gateways.provider import KEY, Provider

DIRECT, PROXY = "https://models.test/v1", "http://litellm.test:4000/v1"
GOOD = make_draft().model_dump_json()


def make_gateway(provider: Provider, base_url: str = DIRECT) -> OpenAICompatibleScriptingGateway:
    profile = OpenAIScripting(
        kind="openai",
        id="writer",
        label="Writer",
        base_url=HttpUrl(base_url),
        model="small-model",
        api_key_env="WRITER_KEY",
        prompt_cost_per_1k_usd=Decimal("0.00025"),
        completion_cost_per_1k_usd=Decimal("0.002"),
    )
    return OpenAICompatibleScriptingGateway(provider.client(base_url), profile)


@pytest.mark.parametrize("base_url", [DIRECT, PROXY])
def test_a_provider_and_a_proxy_are_asked_the_same_way(base_url: str) -> None:
    provider = Provider(GOOD)
    reply = make_gateway(provider, base_url).write(make_script_request(version=3))
    assert str(provider.asked[0].url) == f"{base_url}/chat/completions"
    assert provider.asked[0].headers["authorization"] == f"Bearer {KEY}"
    asked = provider.sent(0)
    assert asked["model"] == "small-model"
    assert asked["response_format"] == {"type": "json_object"}
    assert reply.script.version == 3
    assert reply.usage == ModelUsage(
        model="small-model", prompt_tokens=1001, completion_tokens=203, estimated_cost_usd=Decimal("0.00065625")
    )


def test_a_script_keeps_our_evidence_and_only_what_it_cites() -> None:
    known = (make_evidence(id="e1", quote="Snails are slow."), make_evidence(id="e2"))
    script = make_gateway(Provider(GOOD)).write(make_script_request(evidence=known)).script
    assert script.evidence == known[:1]


def test_a_server_that_counts_no_tokens_is_accepted() -> None:
    usage = make_gateway(Provider(GOOD, counts_tokens=False)).write(make_script_request()).usage
    assert usage.prompt_tokens == 0
    assert usage.estimated_cost_usd == 0


UNKNOWN_EVIDENCE = make_draft(scenes=(make_scene(evidence_ids=("e9",)),)).model_dump_json()


@pytest.mark.parametrize(
    ("bad", "problem"),
    [("Here is your film!", "Invalid JSON"), ('{"title": "x"}', "logline: Field required"), (UNKNOWN_EVIDENCE, "e9")],
)
def test_an_invalid_answer_goes_back_once_with_what_is_wrong(bad: str, problem: str) -> None:
    provider = Provider(bad, GOOD)
    reply = make_gateway(provider).write(make_script_request())
    answer, complaint = provider.sent(1)["messages"][-2:]
    assert answer == {"role": "assistant", "content": bad}
    assert problem in complaint["content"]
    assert reply.usage.prompt_tokens == 2002


def test_two_invalid_answers_are_the_end_and_both_are_paid_for() -> None:
    provider = Provider("no", "no", GOOD)
    with pytest.raises(ScriptRejected, match="writer did not write a valid script") as caught:
        make_gateway(provider).write(make_script_request())
    assert len(provider.asked) == 2
    assert caught.value.usage
    assert caught.value.usage.estimated_cost_usd == Decimal("0.0013125")


def test_an_answer_is_paid_for_even_if_its_correction_never_comes() -> None:
    with pytest.raises(ModelUnavailable) as caught:
        make_gateway(Provider("no", 503)).write(make_script_request())
    assert caught.value.usage
    assert caught.value.usage.prompt_tokens == 1001


NOTHING_IN_IT = httpx2.Response(200, json={"choices": [{"message": None}], "usage": {"prompt_tokens": None}})


def test_an_empty_answer_is_an_invalid_script() -> None:
    provider = Provider(NOTHING_IN_IT, httpx2.Response(200, json={"choices": []}))
    with pytest.raises(ScriptRejected) as caught:
        make_gateway(provider).write(make_script_request())
    assert caught.value.usage
    assert caught.value.usage.prompt_tokens == 0


def test_a_web_page_is_no_answer() -> None:
    with pytest.raises(ModelRefused, match="writer does not answer as an OpenAI API does"):
        make_gateway(Provider(httpx2.Response(200, text="<html>Welcome</html>"))).write(make_script_request())
