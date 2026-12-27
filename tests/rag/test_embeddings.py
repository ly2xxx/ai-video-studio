import json
from typing import Any

import httpx2
import pytest

from studio.gateways.catalog import OpenAIEmbedding
from studio.gateways.errors import ModelError, ModelRefused, ModelUnavailable
from studio.rag.embeddings import HashEmbedding, OpenAICompatibleEmbedding
from tests.gateways.provider import Answer, Provider

ADDRESS = "https://models.test/v1"
PROFILE = OpenAIEmbedding.model_validate(
    {
        "kind": "openai",
        "id": "numbers",
        "label": "Numbers",
        "base_url": ADDRESS,
        "model": "small",
        "api_key_env": "KEY",
        "dimensions": 2,
    }
)


def test_a_word_counts_whatever_its_case_and_a_chinese_or_japanese_sign_is_a_word() -> None:
    words = HashEmbedding(dimensions=512)
    assert words.get_query_embedding("Snail, snail!") == words.get_text_embedding("SNAIL snail")
    assert words.get_text_embedding("snail") != words.get_text_embedding("snail snail")
    assert sum(words.get_text_embedding("蜗牛很慢")) == 4
    assert sum(words.get_text_embedding("のろい")) == 3


@pytest.mark.parametrize("text", ["", "…"])
def test_a_text_without_words_still_has_a_direction(text: str) -> None:
    numbers = HashEmbedding(dimensions=8).get_text_embedding(text)
    assert len(numbers) == 8
    assert any(numbers)


def vectors(*indexes: int, size: int = 2) -> httpx2.Response:
    """An answer with one vector for each index, which starts with it."""
    return holding(
        [{"object": "embedding", "index": index, "embedding": [index, *[0.5] * (size - 1)]} for index in indexes]
    )


def holding(data: Any) -> httpx2.Response:
    usage = {"prompt_tokens": 1, "total_tokens": 1}
    return httpx2.Response(200, json={"object": "list", "model": "small", "data": data, "usage": usage})


def make_embedding(*answers: Answer) -> tuple[OpenAICompatibleEmbedding, Provider]:
    provider = Provider(*answers)
    return OpenAICompatibleEmbedding(provider.client(ADDRESS), PROFILE), provider


def test_many_texts_are_asked_for_at_once_and_come_back_in_order() -> None:
    embedding, provider = make_embedding(vectors(1, 0))
    assert embedding.get_text_embedding_batch(["first", "second"]) == [[0, 0.5], [1, 0.5]]
    assert provider.sent(0) == {
        "model": "small",
        "input": ["first", "second"],
        "dimensions": 2,
        "encoding_format": "float",
    }


def test_no_more_than_a_hundred_texts_are_sent_at_once() -> None:
    embedding, provider = make_embedding(vectors(*range(100)), vectors(*range(100)), vectors(0))
    assert len(embedding.get_text_embedding_batch([f"text {number}" for number in range(201)])) == 201
    assert [len(json.loads(request.content)["input"]) for request in provider.asked] == [100, 100, 1]


@pytest.mark.parametrize(
    ("answer", "error", "message"),
    [
        (503, ModelUnavailable, "numbers answered 503"),
        (httpx2.Response(200, json={"ok": True}), ModelRefused, "did not give 2 numbers for each text"),
        (httpx2.Response(200, text="<html>Welcome!</html>"), ModelRefused, "does not answer as an OpenAI API does"),
        (vectors(0), ModelRefused, "did not give 2 numbers for each text"),
        (vectors(0, 0), ModelRefused, "did not give 2 numbers for each text"),
        (vectors(0, 1, 1), ModelRefused, "did not give 2 numbers for each text"),
        (vectors(0, 1, size=3), ModelRefused, "did not give 2 numbers for each text"),
        (holding({"error": "busy"}), ModelRefused, "did not give 2 numbers for each text"),
        (holding([None, None]), ModelRefused, "did not give 2 numbers for each text"),
        (holding([{"index": 0, "embedding": [0, 0]}, {"index": 1, "embedding": [1, 0]}]), ModelRefused, "did not give"),
        (holding([{"index": 0, "embedding": [None, 1]}, {"index": 1, "embedding": [1, 0]}]), ModelRefused, "not give"),
    ],
)
def test_an_error_is_told_in_our_words(answer: Answer, error: type[ModelError], message: str) -> None:
    embedding, _ = make_embedding(answer)
    with pytest.raises(error, match=message):
        embedding.get_text_embedding_batch(["snail", "road"])
