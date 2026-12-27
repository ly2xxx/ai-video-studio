import pytest

from studio.artifacts import ArtifactNotFound, InMemoryArtifactStore


def test_a_file_is_kept_replaced_and_deleted() -> None:
    store = InMemoryArtifactStore()
    store.put("runs/1/b", b"old", "text/plain")
    store.put("runs/1/b", b"new", "text/plain")
    store.put("runs/1/a", b"a", "text/plain")
    store.put("runs/2/a", b"other", "text/plain")
    assert store.get("runs/1/b") == b"new"
    assert store.list_keys("runs/1/") == ["runs/1/a", "runs/1/b"]
    store.delete(["runs/1/a", "runs/1/never"])
    assert not store.exists("runs/1/a")
    assert store.exists("runs/2/a")
    with pytest.raises(ArtifactNotFound, match="runs/1/a"):
        store.get("runs/1/a")
