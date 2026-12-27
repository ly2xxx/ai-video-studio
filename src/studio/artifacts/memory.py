"""Files in memory, for tests and a first look."""

from collections.abc import Iterable
from pathlib import Path
from urllib.parse import quote

from studio.artifacts.base import ArtifactNotFound


class InMemoryArtifactStore:
    def __init__(self) -> None:
        self._files: dict[str, bytes] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:  # noqa: ARG002  # nothing serves these files
        self._files[key] = data

    def put_file(self, key: str, path: Path, content_type: str) -> None:
        self.put(key, path.read_bytes(), content_type)

    def get(self, key: str) -> bytes:
        try:
            return self._files[key]
        except KeyError:
            raise ArtifactNotFound(key) from None

    def download_to(self, key: str, path: Path) -> None:
        data, half = self.get(key), path.with_name(path.name + ".part")
        try:
            half.write_bytes(data)
            half.replace(path)
        finally:
            half.unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return key in self._files

    def list_keys(self, prefix: str) -> list[str]:
        # A copy, because a request can put a file while the worker looks for others.
        return sorted(key for key in list(self._files) if key.startswith(prefix))

    def delete(self, keys: Iterable[str]) -> None:
        for key in keys:
            self._files.pop(key, None)

    def presign_get(self, key: str, expires_seconds: int, *, save_as: str | None = None) -> str:
        saved = f"&save_as={quote(save_as)}" if save_as else ""
        return f"https://memory.invalid/{quote(key)}?expires={expires_seconds}{saved}"

    def check(self) -> None:
        """Memory always answers."""
