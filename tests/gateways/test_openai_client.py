import httpx2
import pytest
from pydantic import HttpUrl, SecretStr

from studio.gateways.errors import ModelError, ModelRefused, ModelTooSlow, ModelUnavailable
from studio.gateways.openai_client import asking, make_client
from tests.gateways.provider import KEY, Answer, Provider

PROMPT = "A film about a secret snail."


def ask(answer: Answer) -> None:
    client = Provider(answer).client("https://models.test/v1")
    with asking("direct"):
        client.chat.completions.create(model="m", messages=[{"role": "user", "content": PROMPT}])


@pytest.mark.parametrize(
    ("answer", "error", "message"),
    [
        (429, ModelUnavailable, "direct answered 429"),
        (500, ModelUnavailable, "direct answered 500"),
        (503, ModelUnavailable, "direct answered 503"),
        (400, ModelRefused, "direct answered 400"),
        (401, ModelRefused, "direct answered 401"),
        (404, ModelRefused, "direct answered 404"),
        (httpx2.ReadTimeout(PROMPT), ModelTooSlow, "direct did not answer within 120 seconds"),
        (httpx2.ConnectError(KEY), ModelUnavailable, "direct can't be reached"),
        (
            httpx2.Response(200, text="{", headers={"content-type": "application/json"}),
            ModelRefused,
            "direct does not answer as an OpenAI API does. Is its address right?",
        ),
    ],
)
def test_an_error_says_what_happened_without_the_key_or_the_prompt(
    answer: Answer, error: type[ModelError], message: str
) -> None:
    with pytest.raises(error) as caught:
        ask(answer)
    assert str(caught.value) == message
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


def test_the_client_waits_and_asks_again_as_we_say() -> None:
    client = make_client(HttpUrl("https://models.test/v1"), SecretStr(KEY))
    assert str(client.base_url) == "https://models.test/v1/"
    assert (client.timeout, client.max_retries) == (120, 2)
