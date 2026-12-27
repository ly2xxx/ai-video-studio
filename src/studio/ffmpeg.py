"""FFmpeg, run as a process of its own, that never outlives the work it was started for."""

import asyncio


class FfmpegFailed(Exception):
    """The message ends with FFmpeg's last words."""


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
            )
        except OSError as error:
            raise FfmpegFailed(f"FFmpeg can't be started as {self._path!r}: {error.strerror}") from error
        try:
            async with asyncio.timeout(self._timeout):
                _, told = await process.communicate()
        except TimeoutError:
            raise FfmpegFailed(f"FFmpeg did not finish within {self._timeout:g} seconds") from None
        finally:
            if process.returncode is None:  # too slow, or the work was cancelled
                process.kill()
                await process.wait()
        if process.returncode:
            raise FfmpegFailed(f"FFmpeg ended with {process.returncode}: {told.decode(errors='replace')[-1000:]}")
