"""The only place where keys are made, so that no name from outside can leave its run's folder."""

from urllib.parse import quote, unquote

LONGEST_NAME = 800  # bytes once it is encoded; S3 takes 1,024 for the whole key


def sources_prefix(run_id: str) -> str:
    return f"runs/{run_id}/sources/"


def source_key(run_id: str, name: str) -> str:
    """The whole name in one part of the key: `a/notes.md` and `b/notes.md` stay apart, and `../x` goes nowhere."""
    encoded = quote(name, safe="")
    if not name.strip() or len(encoded) > LONGEST_NAME:
        raise ValueError("a file's name must not be empty, or longer than 800 bytes")
    if name in {".", ".."} or "\0" in name:  # `quote` leaves dots alone, and these two mean folders
        raise ValueError(f"{name!r} is not a name for a file")
    return sources_prefix(run_id) + encoded


def source_name(key: str) -> str:
    return unquote(key.rpartition("/")[2])
