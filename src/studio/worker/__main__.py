"""`python -m studio.worker`: does what waits in the queue, until it is told to stop."""

import asyncio
import logging
import os

from studio.container import open_container
from studio.logs import start_logging
from studio.settings import Settings
from studio.worker.arq_dispatcher import open_queue
from studio.worker.process import work


def main() -> None:
    start_logging()
    settings = Settings()
    if settings.redis_url is None:
        raise SystemExit("set STUDIO_REDIS_URL: that is where the work waits")
    with open_queue(settings.redis_url) as queue, open_container(settings, os.environ, queue) as container:
        asyncio.run(work(container, queue))
    # Python would wait here for threads that still talk to a model, until Kubernetes loses its patience.
    logging.shutdown()
    os._exit(0)


if __name__ == "__main__":
    main()
