"""`python -m studio.api`: the API. Without Redis it does the work, too."""

import os
import signal
import sys

import uvicorn

from studio.api.app import create_app
from studio.container import Container, open_container
from studio.logs import start_logging
from studio.settings import Settings
from studio.worker.arq_dispatcher import open_queue
from studio.worker.inline import InlineDispatcher
from studio.worker.local import connected


def main() -> None:
    start_logging()
    # Uvicorn answers its last requests and then sends itself the signal again, which would end the process on the
    # spot. As an exception it leaves the `with` below properly, so what is queued is finished.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())
    settings = Settings()
    if settings.redis_url is not None:
        with open_queue(settings.redis_url) as queue, open_container(settings, os.environ, queue) as container:
            _serve(container)
        return
    dispatcher = InlineDispatcher()
    with (
        open_container(settings, os.environ, dispatcher) as container,
        connected(container, dispatcher),
        dispatcher.working(),
    ):
        _serve(container)


def _serve(container: Container) -> None:
    settings = container.settings
    uvicorn.run(create_app(container), host=settings.api_host, port=settings.api_port, log_config=None)


if __name__ == "__main__":
    main()
