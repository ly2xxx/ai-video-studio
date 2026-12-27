"""What the database says there is to do. The queue only makes it quick: losing the queue loses no work."""

import logging
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime

from studio.domain import InvalidTransition, JobStatus, OutcomePath, RunStatus, newest_jobs, takeover_reason, utc_now
from studio.graph.dispatcher import RenderDispatcher
from studio.store.run_store import RunStore, Step

log = logging.getLogger(__name__)

UNFINISHED_JOBS = frozenset({JobStatus.PENDING, JobStatus.SUBMITTED, JobStatus.RETRY_SCHEDULED})


BY_THE_WORKFLOW = frozenset({RunStatus.CREATED, RunStatus.DRAFTING, RunStatus.AWAITING_APPROVAL, RunStatus.ASSEMBLING})


def by_worker(event: str) -> Step:
    return Step(actor="worker", node="render_scene", event=event)


def settle(store: RunStore, dispatcher: RenderDispatcher, run_id: str, *, follow_up: bool = True) -> None:
    """See what the scenes add up to. The run needs a person as soon as one scene does; the others still finish."""
    if store.get_run(run_id).status is not RunStatus.RENDERING:
        return
    jobs = store.list_jobs(run_id)
    if why := takeover_reason(jobs):
        with suppress(InvalidTransition):  # another worker saw it at the same moment
            store.transition(
                run_id,
                RunStatus.HUMAN_TAKEOVER,
                by_worker("human_takeover"),
                outcome=OutcomePath.HUMAN_TAKEOVER,
                stop_reason=why,
            )
    elif all(job.status is JobStatus.SUCCEEDED for job in newest_jobs(jobs)):
        dispatcher.advance_run(run_id, follow_up=follow_up)


def recover_stalled_work(store: RunStore, dispatcher: RenderDispatcher, clock: Callable[[], datetime] = utc_now) -> int:
    """Queue again whatever is due. What is queued or under way already isn't doubled: the queue knows its name."""
    found = 0
    for run in store.list_runs_in(BY_THE_WORKFLOW):
        waits = run.status is RunStatus.AWAITING_APPROVAL
        if waits and (run.script_version is None or store.get_review(run.id, run.script_version) is None):
            continue
        dispatcher.advance_run(run.id, follow_up=False)
        found += 1
    for job in store.list_jobs_in(UNFINISHED_JOBS):
        if job.retry is not None and job.status is JobStatus.RETRY_SCHEDULED and job.retry.next_attempt_at > clock():
            continue
        dispatcher.render_scene(job.id, job.attempt)
        found += 1
    for task in store.list_pending_compensations():
        dispatcher.compensate(task.id)
        found += 1
    for run in store.list_runs_in({RunStatus.RENDERING}):
        settle(store, dispatcher, run.id, follow_up=False)
    return found
