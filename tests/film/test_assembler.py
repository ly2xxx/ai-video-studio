from collections.abc import Sequence
from pathlib import Path

import pytest

from studio.artifacts import InMemoryArtifactStore, captions_key, film_key
from studio.film.assembler import FilmAssembler
from studio.film.joiner import AssemblyFailed, Clip
from tests.builders import RUN_ID, make_result, make_run, make_scene, make_script

SCRIPT = make_script(version=3, scenes=(make_scene(id="s01"), make_scene(id="s02", narration="Sam arrives.")))
CLIPS = {
    "s02": make_result(scene_id="s02", clip_key="runs/r/clips/b.mp4", duration_seconds=4.0),
    "s01": make_result(scene_id="s01", clip_key="runs/r/clips/a.mp4", duration_seconds=8.0),
}


class Joiner:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.folders: list[Path] = []

    def join(self, clips: Sequence[Clip], resolution: str, destination: Path) -> None:
        assert resolution == make_run().video_model.resolution
        self.folders.append(destination.parent)
        destination.write_bytes(b"+".join(clip.path.read_bytes() for clip in clips))
        if self.error is not None:
            raise self.error


@pytest.fixture
def artifacts() -> InMemoryArtifactStore:
    store = InMemoryArtifactStore()
    store.put("runs/r/clips/a.mp4", b"first", "video/mp4")
    store.put("runs/r/clips/b.mp4", b"second", "video/mp4")
    return store


@pytest.fixture
def scratch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr("tempfile.tempdir", None)  # Python remembers the folder it found first
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    return tmp_path


def test_the_film_has_the_order_of_the_script_and_its_captions(artifacts: InMemoryArtifactStore, scratch: Path) -> None:
    joiner = Joiner()
    for _ in range(2):  # a worker that takes over does it again
        FilmAssembler(artifacts, joiner).assemble(make_run(), SCRIPT, CLIPS)
    assert artifacts.get(film_key(RUN_ID, 3)) == b"first+second"
    captions = artifacts.get(captions_key(RUN_ID, 3)).decode()
    assert captions.startswith("WEBVTT\n")
    assert "00:00:08.000 --> 00:00:12.000\nSam arrives." in captions
    assert [folder.parent for folder in joiner.folders] == [scratch, scratch]
    assert list(scratch.iterdir()) == []


def test_a_film_that_fails_leaves_nothing(artifacts: InMemoryArtifactStore, scratch: Path) -> None:
    with pytest.raises(AssemblyFailed):
        FilmAssembler(artifacts, Joiner(AssemblyFailed("no"))).assemble(make_run(), SCRIPT, CLIPS)
    assert not artifacts.exists(film_key(RUN_ID, 3))
    assert list(scratch.iterdir()) == []
