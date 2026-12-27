"""What the studio knows about its file storage."""

from collections.abc import Iterable
from typing import Protocol


class ArtifactNotFound(LookupError):
    def __init__(self, key: str) -> None:
        super().__init__(f"there is no artifact {key!r}")
        self.key = key


class ArtifactStore(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None:
        """Replaces what is there."""
        ...

    def get(self, key: str) -> bytes:
        """Raises `ArtifactNotFound`."""
        ...

    def exists(self, key: str) -> bool: ...

    def list_keys(self, prefix: str) -> list[str]:
        """In alphabetical order."""
        ...

    def delete(self, keys: Iterable[str]) -> None:
        """Keys that aren't there are no error, so cleaning up can run twice."""
        ...
