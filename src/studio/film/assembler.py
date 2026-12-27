"""Takes a run's clips from the storage, and puts the film and its captions there."""

from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryDirectory

from studio.artifacts import ArtifactStore, captions_key, film_key
from studio.domain import FilmRun, FilmScript, RenderResult
from studio.film.captions import make_captions
from studio.film.joiner import Clip, FilmJoiner


class FilmAssembler:
    def __init__(self, artifacts: ArtifactStore, joiner: FilmJoiner) -> None:
        self._artifacts = artifacts
        self._joiner = joiner

    def assemble(self, run: FilmRun, script: FilmScript, clips: Mapping[str, RenderResult]) -> None:
        """`clips` has one for each scene. Done twice, it leaves the same two files; `TMPDIR` says where it works."""
        lines = [(scene.narration, clips[scene.id].duration_seconds) for scene in script.scenes]
        with TemporaryDirectory(prefix="film-") as name:
            folder = Path(name)
            files = [self._fetch(clips[scene.id], folder / f"{scene.id}.mp4") for scene in script.scenes]
            film = folder / "film.mp4"
            self._joiner.join(files, run.video_model.resolution, film)
            self._artifacts.put_file(film_key(run.id, script.version), film, "video/mp4")
        self._artifacts.put(captions_key(run.id, script.version), make_captions(lines).encode(), "text/vtt")

    def _fetch(self, result: RenderResult, path: Path) -> Clip:
        self._artifacts.download_to(result.clip_key, path)
        return Clip(path, result.duration_seconds)
