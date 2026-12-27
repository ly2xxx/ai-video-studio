"""Joins clips into one MP4. Models give clips of different sizes and speeds, with sound or without."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from studio.ffmpeg import Ffmpeg, FfmpegFailed, FfmpegStopped


class AssemblyFailed(Exception):
    """The clips are there, but no film can be made of them."""


@dataclass(frozen=True)
class Clip:
    path: Path
    seconds: float


class FilmJoiner(Protocol):
    def join(self, clips: Sequence[Clip], resolution: str, destination: Path) -> None:
        """Raises `AssemblyFailed` when these clips make no film, now or later. It may leave files of its own beside
        `destination`."""
        ...


class FfmpegJoiner:
    def __init__(self, ffmpeg: Ffmpeg) -> None:
        self._ffmpeg = ffmpeg

    def join(self, clips: Sequence[Clip], resolution: str, destination: Path) -> None:
        """One clip after the other gets the film's shape, so that a long film needs no more memory than a short one."""
        parts = [clip.path.with_suffix(".mov") for clip in clips]
        listing = destination.with_suffix(".txt")
        listing.write_text("".join(f"file '{part.name}'\n" for part in parts))
        try:
            for clip, part in zip(clips, parts, strict=True):
                asyncio.run(self._ffmpeg.run(*_shape(clip, resolution, part)))
            asyncio.run(self._ffmpeg.run(*_concatenate(listing, destination)))
        except FfmpegStopped:
            raise
        except FfmpegFailed as error:
            raise AssemblyFailed(f"the clips can't be joined: {error}") from error


def _shape(clip: Clip, resolution: str, part: Path) -> list[str]:
    """Exactly as long as it was paid for: a clip that is a little short stands still at its end."""
    width, height = (int(side) // 2 * 2 for side in resolution.split("x"))  # H.264 wants even numbers
    picture = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:-1:-1,"
        "setsar=1,fps=24,format=yuv420p,tpad=stop=-1:stop_mode=clone"
    )
    return [
        *("-i", str(clip.path), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"),
        *("-map", "0:v:0", "-map", "0:a:0?", "-map", "1:a:0"),  # the first sound is the clip's, or else silence
        *("-vf", picture, "-af", "apad", "-t", f"{clip.seconds:g}"),
        *("-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"),
        *("-f", "mov", str(part)),
    ]


def _concatenate(listing: Path, destination: Path) -> list[str]:
    return [
        *("-f", "concat", "-i", str(listing), "-map", "0:v:0", "-map", "0:a:0"),
        *("-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-f", "mp4", str(destination)),
    ]
