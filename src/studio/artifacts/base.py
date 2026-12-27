"""What the studio knows about its file storage."""

from collections.abc import Iterable
from pathlib import Path
from typing import Protocol


class ArtifactNotFound(LookupError):
    def __init__(self, key: str) -> None:
        super().__init__(f"there is no artifact {key!r}")
        self.key = key


class ArtifactStoreUnavailable(Exception):
    """The storage didn't answer, or refused. Trying again later may help."""


class ArtifactStore(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None:
        """Replaces what is there."""
        ...

    def put_file(self, key: str, path: Path, content_type: str) -> None:
        """Like `put`, without reading the whole file into memory."""
        ...

    def get(self, key: str) -> bytes:
        """Raises `ArtifactNotFound`."""
        ...

    def download_to(self, key: str, path: Path) -> None:
        """Like `get`, into a file. When it fails, there is no half of a file at `path`."""
        ...

    def exists(self, key: str) -> bool: ...

    def list_keys(self, prefix: str) -> list[str]:
        """In alphabetical order."""
        ...

    def delete(self, keys: Iterable[str]) -> None:
        """Keys that aren't there are no error, so cleaning up can run twice."""
        ...

    def presign_get(self, key: str, expires_seconds: int, *, save_as: str | None = None) -> str:
        """An address where a browser finds the file, for a while. It isn't checked whether the file is there.
        With `save_as`, a plain file name, the browser keeps the file instead of showing it.
        It can end sooner: a link that a role has signed ends with the role's credentials. Then ask for a new one."""
        ...

    def check(self) -> None:
        """Raises `ArtifactStoreUnavailable` when files can't be stored."""
        ...
