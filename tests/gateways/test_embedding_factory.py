import pytest

from studio.gateways.catalog import load_catalog
from studio.gateways.factory import MissingKey, make_embedding
from studio.rag.embeddings import HashEmbedding, OpenAICompatibleEmbedding

CATALOG = load_catalog()


def test_the_demo_needs_no_key() -> None:
    embedding = make_embedding(CATALOG.embedding_profile("mock"), {})
    assert isinstance(embedding, HashEmbedding)
    assert embedding.dimensions == 64


@pytest.mark.parametrize(("profile_id", "variable"), [("direct", "OPENAI_API_KEY"), ("litellm", "LITELLM_API_KEY")])
def test_a_model_needs_the_key_its_profile_names(profile_id: str, variable: str) -> None:
    profile = CATALOG.embedding_profile(profile_id)
    assert isinstance(make_embedding(profile, {variable: "k"}), OpenAICompatibleEmbedding)
    with pytest.raises(MissingKey, match=f"'{profile_id}' needs the environment variable {variable}"):
        make_embedding(profile, {})
