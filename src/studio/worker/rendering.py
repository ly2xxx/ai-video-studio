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
from studio.telemetry.traced import TracedRenderer, TracedVideo
from studio.worker.render_service import RenderService, SceneRenderer


@asynccontextmanager
async def open_render_service(container: Container) -> AsyncIterator[SceneRenderer]:
    tracer = container.tracing.get_tracer("studio")
    clip_maker = FfmpegClipMaker(Ffmpeg(container.settings.ffmpeg))
    async with httpx2.AsyncClient() as http:

        @cache  # the offline model remembers what it was asked
        def video(chosen: VideoModelConfig) -> VideoGateway:
            profile = container.catalog.video_profile_of(chosen)
            return TracedVideo(make_video_gateway(profile, container.environ, http, clip_maker), chosen, tracer)

        service = RenderService(container.store, container.artifacts, video, container.dispatcher)
        yield TracedRenderer(service, container.store)
