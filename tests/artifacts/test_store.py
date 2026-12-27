"""What every artifact store does. The same tests run in memory and against S3."""

from pathlib import Path

import pytest

from studio.artifacts import ArtifactNotFound, ArtifactStore, InMemoryArtifactStore


def test_a_file_is_kept_and_replaced(artifacts: ArtifactStore) -> None:
    artifacts.put("runs/1/b", b"old", "text/plain")
    artifacts.put("runs/1/b", b"new", "text/plain")
    assert artifacts.get("runs/1/b") == b"new"


def test_a_file_goes_from_disk_to_disk(artifacts: ArtifactStore, tmp_path: Path) -> None:
    here, there = tmp_path / "here.mp4", tmp_path / "there.mp4"
    here.write_bytes(bytes(range(256)) * 40_000)  # more than S3 takes in one part
    artifacts.put_file("runs/1/film/1.mp4", here, "video/mp4")
    artifacts.download_to("runs/1/film/1.mp4", there)
    assert there.read_bytes() == here.read_bytes()


def test_a_missing_file_is_named_and_leaves_nothing_behind(artifacts: ArtifactStore, tmp_path: Path) -> None:
    with pytest.raises(ArtifactNotFound, match="runs/1/a"):
        artifacts.get("runs/1/a")
    with pytest.raises(ArtifactNotFound, match="runs/1/a"):
        artifacts.download_to("runs/1/a", tmp_path / "a")
    assert list(tmp_path.iterdir()) == []
    assert not artifacts.exists("runs/1/a")


def test_a_disk_that_is_full_leaves_the_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """In memory only: boto3 downloads next to the file as well, and has tests of its own."""

    def full(*_: object) -> None:
        raise OSError("disk full")

    artifacts = InMemoryArtifactStore()
    artifacts.put("runs/1/a", b"new", "text/plain")
    (tmp_path / "a").write_bytes(b"old")
    monkeypatch.setattr(Path, "replace", full)
    with pytest.raises(OSError, match="disk full"):
        artifacts.download_to("runs/1/a", tmp_path / "a")
    assert [(file.name, file.read_bytes()) for file in tmp_path.iterdir()] == [("a", b"old")]


def test_keys_are_listed_in_order_and_only_those_of_the_prefix(artifacts: ArtifactStore) -> None:
    for key in ("runs/1/b", "runs/1/a%20b", "runs/1/a", "runs/10/a", "runs/2/a"):
        artifacts.put(key, b"", "text/plain")
    assert artifacts.list_keys("runs/1/") == ["runs/1/a", "runs/1/a%20b", "runs/1/b"]
    assert artifacts.list_keys("runs/3/") == []


def test_deleting_can_run_twice(artifacts: ArtifactStore) -> None:
    artifacts.put("tmp/1/a", b"", "text/plain")
    artifacts.put("runs/1/a", b"", "text/plain")
    for _ in range(2):
        artifacts.delete(["tmp/1/a", "tmp/1/never"])
    artifacts.delete([])
    assert not artifacts.exists("tmp/1/a")
    assert artifacts.exists("runs/1/a")


def test_a_link_names_the_file_and_ends(artifacts: ArtifactStore) -> None:
    link = artifacts.presign_get("runs/1/film/1.mp4", 60)
    assert link.startswith("https://")
    assert "runs/1/film/1.mp4?" in link
    assert "xpires=60" in link
    assert "sam.mp4" not in link
    assert "sam.mp4" in artifacts.presign_get("runs/1/film/1.mp4", 60, save_as="sam.mp4")


def test_a_store_that_answers_passes_its_check(artifacts: ArtifactStore) -> None:
    artifacts.check()
