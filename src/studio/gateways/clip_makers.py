"""The clips of the offline model: a real film, or a few bytes for tests that don't look at it."""

import hashlib
from pathlib import Path
from typing import Protocol

from studio.ffmpeg import Ffmpeg


class ClipMaker(Protocol):
    async def make(self, destination: Path, key: str, seconds: int, resolution: str) -> None:
        """The same clip for the same key. When it fails, there is no half of a clip at `destination`."""
        ...


class BytesClipMaker:
    async def make(self, destination: Path, key: str, seconds: int, resolution: str) -> None:
        destination.write_bytes(f"clip {key} {seconds}s {resolution}".encode())


class FfmpegClipMaker:
    """A white square crosses a plain colour, which comes from the key."""

    def __init__(self, ffmpeg: Ffmpeg) -> None:
        self._ffmpeg = ffmpeg

    async def make(self, destination: Path, key: str, seconds: int, resolution: str) -> None:
        colour, height = hashlib.sha256(key.encode()).hexdigest()[:6], int(resolution.partition("x")[2])
        length, half = f"r=24:d={seconds}", destination.with_name(destination.name + ".part")
        arguments = (
            *("-f", "lavfi", "-i", f"color=0x{colour}:s={resolution}:{length}"),
            *("-f", "lavfi", "-i", f"color=white:s={height // 6}x{height // 6}:{length}"),
            *("-filter_complex", f"overlay=x=(W-w)*t/{seconds}:y=(H-h)/2,format=yuv420p"),
            *("-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-flags:v", "+bitexact"),
            *("-fflags", "+bitexact", "-movflags", "+faststart", "-f", "mp4"),
            str(half),
        )
        try:
            await self._ffmpeg.run(*arguments)
            half.replace(destination)
        finally:
            half.unlink(missing_ok=True)
