"""FFmpeg, run as a process of its own, that never outlives the work it was started for."""

import asyncio
import os
from errno import ENOSPC


class FfmpegFailed(Exception):
    """The message ends with FFmpeg's last words."""


class FfmpegStopped(FfmpegFailed):
    """It didn't get to the end, for a reason that has nothing to do with its files. Another time it may."""


STOPPED_BY_A_SIGNAL = 255
"""How FFmpeg ends when it is asked to."""


class Ffmpeg:
    def __init__(self, path: str = "ffmpeg", timeout_seconds: float = 300) -> None:
        self._path = path
        self._timeout = timeout_seconds

    async def run(self, *arguments: str) -> None:
        """The arguments are a list and never pass through a shell, so no file name can become a command."""
        try:
            process = await asyncio.create_subprocess_exec(
                self._path,
                *("-hide_banner", "-nostdin", "-loglevel", "error", "-y"),
                *arguments,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,  # Ctrl-C is for the studio, which lets its work finish
            )
        except OSError as error:
            raise FfmpegStopped(f"FFmpeg can't be started as {self._path!r}: {error.strerror}") from error
        try:
            async with asyncio.timeout(self._timeout):
                _, told = await process.communicate()
        except TimeoutError:
            raise FfmpegStopped(f"FFmpeg did not finish within {self._timeout:g} seconds") from None
        finally:
            if process.returncode is None:  # too slow, or the work was cancelled
                process.kill()
                await process.wait()
        if process.returncode:
            words = told.decode(errors="replace")
            by_itself = process.returncode in range(1, STOPPED_BY_A_SIGNAL) and os.strerror(ENOSPC) not in words
            kind = FfmpegFailed if by_itself else FfmpegStopped
            raise kind(f"FFmpeg ended with {process.returncode}: {words[-1000:]}")
