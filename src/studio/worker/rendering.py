"""Opens what rendering needs. It lives in one event loop, unlike the rest of the studio."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import cache

import httpx2

from studio.container import Container
from studio.domain import VideoModelConfig
from studio.ffmpeg import Ffmpeg
from studio.gateways.clip_makers import FfmpegClipMaker
from studio.gateways.factory import make_video_gateway
from studio.gateways.video import VideoGateway
from studio.worker.render_service import RenderService


@asynccontextmanager
async def open_render_service(container: Container) -> AsyncIterator[RenderService]:
    clip_maker = FfmpegClipMaker(Ffmpeg(container.settings.ffmpeg))
    async with httpx2.AsyncClient() as http:

        @cache  # the offline model remembers what it was asked
        def video(chosen: VideoModelConfig) -> VideoGateway:
            return make_video_gateway(container.catalog.video_profile_of(chosen), container.environ, http, clip_maker)

        yield RenderService(container.store, container.artifacts, video, container.dispatcher)
