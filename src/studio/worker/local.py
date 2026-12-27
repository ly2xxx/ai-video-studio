"""Does the work in the API's own process, for a first look at the studio with no Redis and no worker."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial

from anyio.from_thread import start_blocking_portal

from studio.container import Container
from studio.worker.inline import Hands, InlineDispatcher
from studio.worker.recovery import recover_stalled_work
from studio.worker.rendering import open_render_service


@contextmanager
def connected(container: Container, dispatcher: InlineDispatcher) -> Iterator[None]:
    """Rendering gets an event loop in a thread of its own, because the work is asked for by plain functions."""
    with (
        start_blocking_portal(name="rendering") as portal,
        portal.wrap_async_context_manager(open_render_service(container)) as service,
    ):
        dispatcher.connect(
            Hands(
                advance=container.runner.advance,
                render=lambda job_id, attempt: portal.call(service.render_scene, job_id, attempt),
                compensate=container.compensator.carry_out,
                recover=partial(recover_stalled_work, container.store, dispatcher),
            )
        )
        yield
