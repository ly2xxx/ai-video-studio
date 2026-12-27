from typing import Any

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


def test_a_file_can_come_while_others_are_looked_for() -> None:
    store = InMemoryArtifactStore()

    class Key(str):
        """While it is looked at, a request in another thread puts a file."""

        def startswith(self, *args: Any) -> bool:
            store.put("runs/2/new", b"", "text/plain")
            return super().startswith(*args)

    store.put(Key("runs/1/a"), b"", "text/plain")
    assert store.list_keys("runs/1/") == ["runs/1/a"]
