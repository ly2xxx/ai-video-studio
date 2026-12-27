"""`python -m studio.api`: the API, and the work it queues, in one process."""

import os
import signal
import sys

import uvicorn

from studio.api.app import create_app
from studio.container import open_container
from studio.logs import start_logging
from studio.settings import Settings
from studio.worker.inline import InlineDispatcher
from studio.worker.local import connected


def main() -> None:
    start_logging()
    # Uvicorn answers its last requests and then sends itself the signal again, which would end the process on the
    # spot. As an exception it leaves the `with` below properly, so what is queued is finished.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())
    settings, dispatcher = Settings(), InlineDispatcher()
    with (
        open_container(settings, os.environ, dispatcher) as container,
        connected(container, dispatcher),
        dispatcher.working(),
    ):
        uvicorn.run(create_app(container), host=settings.api_host, port=settings.api_port, log_config=None)


if __name__ == "__main__":
    main()
