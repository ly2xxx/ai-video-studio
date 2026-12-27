"""FFmpeg for real: the clips it makes, and that it never outlives its work."""

import asyncio
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest
from imageio_ffmpeg import get_ffmpeg_exe

from studio.ffmpeg import Ffmpeg, FfmpegFailed, FfmpegStopped
from studio.gateways.clip_makers import FfmpegClipMaker

FFMPEG = Ffmpeg(get_ffmpeg_exe())


def about(file: Path) -> str:
    asked = subprocess.run([get_ffmpeg_exe(), "-i", str(file)], capture_output=True, text=True, check=False)  # noqa: S603
    return asked.stderr


def test_a_key_always_makes_the_same_clip(tmp_path: Path) -> None:
    clips = [tmp_path / name for name in ("a.mp4", "again.mp4", "b.mp4")]
    for clip, key in zip(clips, ("a", "a", "b"), strict=True):
        asyncio.run(FfmpegClipMaker(FFMPEG).make(clip, key, 2, "320x180"))
    assert clips[0].read_bytes() == clips[1].read_bytes()
    assert clips[0].read_bytes() != clips[2].read_bytes()
    assert "Duration: 00:00:02.00" in about(clips[0])
    assert "h264" in about(clips[0])
    assert "320x180" in about(clips[0])


def test_a_clip_that_is_not_finished_leaves_nothing_behind(tmp_path: Path) -> None:
    slow = FfmpegClipMaker(Ffmpeg(get_ffmpeg_exe(), timeout_seconds=0.3))
    with pytest.raises(FfmpegFailed, match="did not finish"):
        asyncio.run(slow.make(tmp_path / "a.mp4", "a", 3600, "1280x720"))
    assert list(tmp_path.iterdir()) == []


def test_its_last_words_are_told() -> None:
    with pytest.raises(FfmpegFailed, match=r"ended with \d+: .*No such file") as failed:
        asyncio.run(FFMPEG.run("-i", "/nowhere.mp4", "-f", "null", "-"))
    assert not isinstance(failed.value, FfmpegStopped)


@pytest.mark.parametrize("ending", ["exit 255", "kill -9 $$", "echo 'No space left on device' >&2; exit 1"])
def test_an_end_from_outside_is_told_apart(tmp_path: Path, ending: str) -> None:
    script = tmp_path / "ffmpeg"
    script.write_text(f"#!/bin/sh\n{ending}\n")
    script.chmod(0o755)
    for path in (script, tmp_path / "missing"):
        with pytest.raises(FfmpegStopped):
            asyncio.run(Ffmpeg(str(path)).run())


def test_it_does_not_hear_what_the_terminal_says_to_the_studio(tmp_path: Path) -> None:
    script = tmp_path / "ffmpeg"
    script.write_text("#!/bin/sh\nps -o sid= -p $$ >&2\nexit 1\n")
    script.chmod(0o755)
    with pytest.raises(FfmpegFailed) as failed:
        asyncio.run(Ffmpeg(str(script)).run())
    assert str(failed.value).split()[-1] != str(os.getsid(0))


ENDLESS = ("-re", "-f", "lavfi", "-i", "color=red:s=32x32", "-f", "null", "-")


def test_it_is_stopped_when_it_takes_too_long() -> None:
    started = time.monotonic()
    with pytest.raises(FfmpegFailed, match=r"within 0\.2 seconds"):
        asyncio.run(Ffmpeg(get_ffmpeg_exe(), timeout_seconds=0.2).run(*ENDLESS))
    assert time.monotonic() - started < 5


def test_it_is_stopped_when_its_work_is_cancelled(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[asyncio.subprocess.Process] = []
    make = asyncio.create_subprocess_exec

    async def watched(*arguments: str, **options: Any) -> asyncio.subprocess.Process:
        started.append(await make(*arguments, **options))
        return started[0]

    async def cancel() -> None:
        work = asyncio.create_task(FFMPEG.run(*ENDLESS))
        while not started:
            await asyncio.sleep(0.01)
        work.cancel()
        with pytest.raises(asyncio.CancelledError):
            await work

    monkeypatch.setattr(asyncio, "create_subprocess_exec", watched)
    asyncio.run(cancel())
    assert started[0].returncode is not None
