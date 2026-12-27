from pathlib import Path

import pytest
from pydantic import ValidationError

from studio.gateways.catalog import DEFAULT_CATALOG, MockEmbedding, OpenAIEmbedding, UnknownProfile, load_catalog

VALID = DEFAULT_CATALOG.read_text(encoding="utf-8")


def test_each_profile_is_found_by_its_id() -> None:
    catalog = load_catalog()
    assert [profile.id for profile in catalog.embedding] == ["mock", "direct", "litellm"]
    assert isinstance(catalog.embedding_profile("mock"), MockEmbedding)
    assert isinstance(catalog.embedding_profile("litellm"), OpenAIEmbedding)
    with pytest.raises(UnknownProfile, match="no model profile 'other'"):
        catalog.embedding_profile("other")


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("  - id: direct", "  - id: mock", "same id"),
        ("dimensions: 64", "dimensions: 0", "dimensions"),
        ("dimensions: 1536", "dimensions: 2001", "dimensions"),
        ("embedding:\n", "embedding: []\nother:\n", "embedding"),
    ],
)
def test_a_mistake_among_them_is_refused(tmp_path: Path, old: str, new: str, problem: str) -> None:
    scripting, title, embedding = VALID.partition("embedding:\n")
    file = tmp_path / "catalog.yaml"
    file.write_text(scripting + (title + embedding).replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError, match=problem):
        load_catalog(file)
