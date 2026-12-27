"""FFmpeg for real: clips as different as those of different models become one film."""

import asyncio
import re
import subprocess
from pathlib import Path

import pytest
from imageio_ffmpeg import get_ffmpeg_exe

from studio.ffmpeg import Ffmpeg, FfmpegStopped
from studio.film.joiner import AssemblyFailed, Clip, FfmpegJoiner

FFMPEG = Ffmpeg(get_ffmpeg_exe())


def make_clip(path: Path, size: str, rate: int, seconds: float, *, sound: bool) -> Path:
    tone = ("-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}") if sound else ()
    asyncio.run(FFMPEG.run("-f", "lavfi", "-i", f"testsrc=s={size}:r={rate}:d={seconds}", *tone, str(path)))
    return path


def told(*arguments: str) -> str:
    asked = subprocess.run([get_ffmpeg_exe(), *arguments], capture_output=True, text=True, check=False)  # noqa: S603
    return asked.stderr


def loudness(film: Path, start: float) -> float:
    """The loudest moment of one second, in decibels."""
    heard = told("-ss", f"{start}", "-t", "1", "-i", str(film), "-af", "volumedetect", "-vn", "-f", "null", "-")
    found = re.search(r"max_volume: (-?[\d.]+) dB", heard)
    assert found, heard
    return float(found[1])


def test_clips_of_two_models_become_one_film(tmp_path: Path) -> None:
    clips = [
        Clip(make_clip(tmp_path / "s01.mp4", "320x180", 30, 1.9, sound=False), 2),  # a little too short
        Clip(make_clip(tmp_path / "s02.mp4", "180x320", 25, 2.3, sound=True), 2),  # too long, and upright
    ]
    film = tmp_path / "film.mp4"
    FfmpegJoiner(FFMPEG).join(clips, "320x180", film)
    about = told("-i", str(film))
    assert "Duration: 00:00:04.0" in about
    assert re.search(r"Video: h264.* 320x180 .* 24 fps", about)
    assert about.count("Audio: aac") == 1
    assert loudness(film, 0.5) < -80
    assert loudness(film, 2.5) > -30
    assert film.read_bytes().index(b"moov") < film.read_bytes().index(b"mdat")  # it plays before it is loaded


def test_a_size_that_no_film_can_have_is_rounded(tmp_path: Path) -> None:
    clip = Clip(make_clip(tmp_path / "s01.mp4", "320x180", 24, 1, sound=False), 1)
    FfmpegJoiner(FFMPEG).join([clip], "213x121", tmp_path / "film.mp4")
    assert " 212x120 " in told("-i", str(tmp_path / "film.mp4"))


def test_what_passes_is_not_the_fault_of_the_clips(tmp_path: Path) -> None:
    clip = Clip(make_clip(tmp_path / "s01.mp4", "320x180", 24, 1, sound=False), 3600)
    with pytest.raises(FfmpegStopped, match="did not finish"):
        FfmpegJoiner(Ffmpeg(get_ffmpeg_exe(), timeout_seconds=0.3)).join([clip], "320x180", tmp_path / "film.mp4")


def test_a_broken_clip_is_told(tmp_path: Path) -> None:
    broken = tmp_path / "s01.mp4"
    broken.write_bytes(b"no film")
    with pytest.raises(AssemblyFailed, match=r"the clips can't be joined: FFmpeg ended with"):
        FfmpegJoiner(FFMPEG).join([Clip(broken, 2)], "320x180", tmp_path / "film.mp4")
