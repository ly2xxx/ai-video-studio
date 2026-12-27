"""Files in memory, for tests and a first look."""

from collections.abc import Iterable

from studio.artifacts.base import ArtifactNotFound


class InMemoryArtifactStore:
    def __init__(self) -> None:
        self._files: dict[str, bytes] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:  # noqa: ARG002  # nothing serves these files
        self._files[key] = data

    def get(self, key: str) -> bytes:
        try:
            return self._files[key]
        except KeyError:
            raise ArtifactNotFound(key) from None

    def exists(self, key: str) -> bool:
        return key in self._files

    def list_keys(self, prefix: str) -> list[str]:
        # A copy, because a request can put a file while the worker looks for others.
        return sorted(key for key in list(self._files) if key.startswith(prefix))

    def delete(self, keys: Iterable[str]) -> None:
        for key in keys:
            self._files.pop(key, None)
