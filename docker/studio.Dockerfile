# The Python side of the studio. The API and the worker are the same code: only the worker has
# FFmpeg, and each starts another command.
#
#   docker build --file docker/studio.Dockerfile --target api .
#   docker build --file docker/studio.Dockerfile --target worker .

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS build
WORKDIR /app
RUN pip install --no-cache-dir uv==0.11.32
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
# First what changes seldom, so that a change of the code doesn't install it all again.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src src
RUN uv sync --locked --no-dev --no-editable

FROM build AS ffmpeg
# The very FFmpeg that the tests use, with its checksum in uv.lock.
RUN UV_PROJECT_ENVIRONMENT=/ffmpeg uv sync --locked --only-group ffmpeg \
 && cp "$(/ffmpeg/bin/python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" /usr/local/bin/ffmpeg

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS base
WORKDIR /app
RUN useradd --uid 10001 --no-create-home studio
COPY --from=build /app/.venv .venv
COPY alembic.ini ./
COPY migrations migrations
ENV PATH=/app/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# By number, because Kubernetes can't see that a name isn't root.
USER 10001

FROM base AS worker
COPY --from=ffmpeg /usr/local/bin/ffmpeg /usr/local/bin/ffmpeg
EXPOSE 8081
CMD ["python", "-m", "studio.worker"]

FROM base AS api
ENV STUDIO_API_HOST=0.0.0.0
EXPOSE 8000
CMD ["python", "-m", "studio.api"]
