"""What the database says there is to do, when the queue has forgotten it."""

from datetime import timedelta

import pytest
from sqlalchemy import Engine

from studio.domain import JobStatus, RenderFailure, RunStatus, evolve
from studio.gateways.mock_video import MockFailure
from studio.worker.recovery import recover_stalled_work
from tests.builders import make_run
from tests.worker.test_render_service import KIND, STEP, Site, Video


@pytest.fixture
def site(engine: Engine) -> Site:
    return Site(engine)


def test_the_recovery_finds_scenes_that_nobody_renders(site: Site) -> None:
    site.film("A road.", "A [bad] shop.", "A hill.")
    worker = site.worker(Video(bad=MockFailure(KIND.RATE_LIMITED)))
    site.step(worker, "job-s01")
    site.step(worker, "job-s02")
    site.finish(worker, "job-s03")
    site.queue.renders.clear()
    recover_stalled_work(site.store, site.queue, site.clock)
    assert sorted(site.queue.renders) == ["job-s01"]  # the second isn't due yet
    site.now += timedelta(minutes=1)
    recover_stalled_work(site.store, site.queue, site.clock)
    assert sorted(site.queue.renders) == ["job-s01", "job-s01", "job-s02"]


def test_the_recovery_finishes_what_a_dead_worker_left_half_done(site: Site) -> None:
    run = site.film("A road.")
    site.store.update_job(evolve(site.job(), status=JobStatus.SUCCEEDED), STEP)
    recover_stalled_work(site.store, site.queue, site.clock)
    assert site.queue.runs == [run.id]
    assert site.queue.follow_ups == []  # it looks every minute, and a film may take longer than that
    failure = RenderFailure(kind=KIND.CONFLICT, message="no")
    site.store.update_job(evolve(site.job(), status=JobStatus.HUMAN_TAKEOVER, failure=failure), STEP)
    recover_stalled_work(site.store, site.queue, site.clock)
    stuck = site.store.get_run(run.id)
    assert (stuck.status, stuck.stop_reason) == (RunStatus.HUMAN_TAKEOVER, "Scene s01: no")


def test_the_recovery_leaves_a_run_that_waits_for_a_person(site: Site) -> None:
    waiting = site.store.create_run(make_run(id="waiting", status=RunStatus.AWAITING_APPROVAL, script_version=1), STEP)
    new = site.store.create_run(make_run(id="new"), STEP)
    recover_stalled_work(site.store, site.queue, site.clock)
    assert (site.queue.runs, site.queue.follow_ups) == ([new.id], [])
    assert site.store.get_run(waiting.id).status is RunStatus.AWAITING_APPROVAL
