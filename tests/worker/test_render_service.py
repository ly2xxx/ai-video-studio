"""One scene, step by step: what is paid, what is saved, and what happens when something goes wrong."""

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

from studio.artifacts import ArtifactStoreUnavailable, InMemoryArtifactStore, clip_key
from studio.domain import (
    FilmRun,
    JobStatus,
    OutcomePath,
    RenderErrorKind,
    RenderFailure,
    RenderJob,
    RunStatus,
    VideoModelConfig,
    evolve,
    idempotency_key,
)
from studio.gateways.clip_makers import BytesClipMaker
from studio.gateways.factory import MissingKey
from studio.gateways.mock_video import MockFailure, MockVideoAdapter
from studio.gateways.video import ProviderJob, VideoGateway, VideoGatewayError, VideoRequest
from studio.store import make_session_factory
from studio.store.run_store import RunStore, Step
from studio.worker import render_service
from studio.worker.render_service import ORDER_PATIENCE, POLL_SECONDS, TROUBLE_SECONDS, RenderService, RetryPolicy
from tests.builders import NOW, make_character, make_job, make_run, make_scene, make_script, make_video_model
from tests.graph.queue import Queue

STEP = Step(actor="test", node="test", event="prepared")
KIND = RenderErrorKind


class Video(MockVideoAdapter):
    """The offline provider, which a test can also make hang, or not answer."""

    def __init__(self, **failures: MockFailure | tuple[MockFailure, ...]) -> None:
        """`busy=…` fails for a prompt with the word `[busy]`."""
        given = {f"[{word}]": some if isinstance(some, tuple) else (some,) for word, some in failures.items()}
        super().__init__(BytesClipMaker(), given)
        self.requests: list[VideoRequest] = []
        self.polled: list[str] = []
        self.answers: list[ProviderJob | VideoGatewayError] = []
        """What the next polls say, before it goes on as usual."""

    async def submit(self, request: VideoRequest) -> ProviderJob:
        self.requests.append(request)
        return await super().submit(request)

    async def poll(self, provider_job_id: str) -> ProviderJob:
        self.polled.append(provider_job_id)
        if self.answers:
            answer = self.answers.pop(0)
            if isinstance(answer, VideoGatewayError):
                raise answer
            return answer
        return await super().poll(provider_job_id)


class Site:
    """A run whose scenes are ready to be rendered, and a clock that a test can move."""

    def __init__(self, engine: Engine) -> None:
        self.now = NOW
        self.store = RunStore(make_session_factory(engine), clock=self.clock)
        self.artifacts = InMemoryArtifactStore()
        self.queue = Queue()

    def clock(self) -> datetime:
        return self.now

    def film(self, *prompts: str, **run: Any) -> FilmRun:
        scenes = tuple(make_scene(id=f"s{n:02}", prompt=prompt) for n, prompt in enumerate(prompts, start=1))
        film = self.store.create_run(make_run(status=RunStatus.RENDERING, **run), STEP)
        self.store.save_script(film.id, make_script(scenes=scenes), STEP)
        jobs = [
            make_job(
                id=f"job-{scene.id}",
                scene_id=scene.id,
                video_model=film.video_model,
                idempotency_key=idempotency_key(film.id, 1, scene.id, film.video_model),
            )
            for scene in scenes
        ]
        self.store.add_jobs(film.id, jobs, STEP)
        return film

    def worker(self, video: VideoGateway | Callable[[VideoModelConfig], VideoGateway], **policy: Any) -> RenderService:
        find = video if callable(video) else lambda _: video
        return RenderService(self.store, self.artifacts, find, self.queue, RetryPolicy(**policy), self.clock)

    def step(self, worker: RenderService, job_id: str = "job-s01", attempt: int | None = None) -> float | None:
        return asyncio.run(worker.render_scene(job_id, attempt or self.job(job_id).attempt))

    def finish(self, worker: RenderService, job_id: str = "job-s01") -> RenderJob:
        """Take every step of this job, and let the time in between pass."""
        while self.job(job_id).status in {JobStatus.PENDING, JobStatus.SUBMITTED, JobStatus.RETRY_SCHEDULED}:
            self.now += timedelta(seconds=self.step(worker, job_id) or 0)
        return self.job(job_id)

    def job(self, job_id: str = "job-s01") -> RenderJob:
        return self.store.get_job(job_id)

    def events(self, run: FilmRun) -> list[str]:
        return [event.event for event in self.store.list_events(run.id)][3:]


@pytest.fixture
def site(engine: Engine) -> Site:
    return Site(engine)


def test_a_scene_is_handed_in_once_and_its_clip_is_kept(site: Site) -> None:
    run, video = site.film("A road."), Video()
    worker = site.worker(video)
    assert site.step(worker) == POLL_SECONDS
    assert (site.job().status, site.job().provider_job_id) == (
        JobStatus.SUBMITTED,
        f"mock-8-1280x720-{site.job().idempotency_key}",
    )
    assert site.step(worker) is None
    assert site.job().status is JobStatus.SUCCEEDED
    (result,) = site.store.list_results(run.id)
    assert (result.clip_key, str(result.cost_usd)) == (clip_key(run.id, site.job().idempotency_key), "0.40")
    assert site.artifacts.get(result.clip_key).startswith(b"clip ")
    assert site.events(run) == ["render_ordered", "render_submitted", "clip_stored", "render_succeeded"]
    assert video.billed == [site.job().idempotency_key]


def test_the_run_goes_on_when_the_last_scene_is_done(site: Site) -> None:
    run = site.film("A road.", "A shop.")
    worker = site.worker(Video())
    site.finish(worker, "job-s01")
    assert site.queue.runs == []
    site.finish(worker, "job-s02")
    assert site.queue.runs == [run.id]


def test_the_model_is_told_who_is_in_the_scene_and_a_length_it_makes(site: Site) -> None:
    model = make_video_model(clip_seconds=(4, 10))
    run = site.film("A road.", video_model=model)
    video = Video()
    site.finish(site.worker(video))
    (request,) = video.requests
    snail = make_character()
    assert request.prompt == f"A road.\n{snail.name}: {snail.description}"
    assert request.duration_seconds == 10
    (result,) = site.store.list_results(run.id)
    assert (result.duration_seconds, str(result.cost_usd)) == (10, "0.50")


# Trying again


@pytest.mark.parametrize(
    "failure",
    [
        MockFailure(KIND.RATE_LIMITED),
        MockFailure(KIND.SERVER_ERROR),
        MockFailure(KIND.TIMEOUT, "answer"),  # the job is made and paid, but nobody hears of it
    ],
)
def test_a_passing_error_is_tried_again_under_the_same_key(site: Site, failure: MockFailure) -> None:
    run, video = site.film("A [bad] road."), Video(bad=failure)
    worker = site.worker(video)
    assert site.step(worker) is None
    job = site.job()
    assert (job.status, job.attempt, job.retry and job.retry.last_error_kind) == ("retry_scheduled", 2, failure.kind)
    assert job.retry is not None
    assert job.retry.idempotency_key == job.idempotency_key
    assert site.queue.renders == ["job-s01"]
    assert site.finish(worker).status is JobStatus.SUCCEEDED
    assert video.submitted == {job.idempotency_key: 2}
    assert video.billed == [job.idempotency_key]
    assert site.events(run)[:2] == ["render_ordered", "retry_with_same_idempotency_key"]
    assert len(site.store.list_results(run.id)) == 1


def test_it_waits_longer_each_time_and_never_starts_early(site: Site) -> None:
    site.film("A [bad] road.")
    worker = site.worker(Video(bad=(MockFailure(KIND.RATE_LIMITED),) * 3), longest_delay_seconds=30)
    waits = []
    for _ in range(3):
        assert site.step(worker) is None
        wait = site.step(worker)  # the queue brought it too early
        assert wait is not None
        waits.append(wait)
        site.now += timedelta(seconds=wait)
    spread = waits[0] / 10
    assert 1 <= spread <= 1.5
    assert waits == pytest.approx([10 * spread, 20 * spread, 30 * spread])


def test_a_person_takes_over_when_it_never_works(site: Site) -> None:
    run, video = site.film("A [bad] road."), Video(bad=(MockFailure(KIND.SERVER_ERROR),) * 9)
    job = site.finish(site.worker(video, max_attempts=3))
    assert (job.status, job.attempt) == (JobStatus.HUMAN_TAKEOVER, 3)
    assert video.submitted.total() == 3
    assert video.billed == []
    assert site.store.get_run(run.id).status is RunStatus.HUMAN_TAKEOVER


def test_a_job_that_broke_at_the_provider_is_handed_in_again(site: Site) -> None:
    site.film("A [bad] road.")
    video = Video(bad=MockFailure(KIND.SERVER_ERROR, "poll"))
    worker = site.worker(video)
    site.step(worker)
    broken = RenderFailure(kind=KIND.SERVER_ERROR, message="out of paint")
    video.answers = [ProviderJob(id="x", state="failed", failure=broken)]
    assert site.step(worker) is None
    assert (site.job().status, site.job().provider_job_id) == (JobStatus.RETRY_SCHEDULED, None)


def test_a_question_that_fails_costs_no_attempt(site: Site) -> None:
    site.film("A road.")
    video = Video()
    worker = site.worker(video)
    site.step(worker)
    video.answers = [VideoGatewayError(RenderFailure(kind=KIND.RATE_LIMITED, message="busy"))] * 8
    assert site.step(worker) == TROUBLE_SECONDS
    assert site.finish(worker).attempt == 1
    assert video.submitted.total() == 1


def test_a_provider_that_takes_too_long_is_asked_about_the_same_job_later(site: Site) -> None:
    run = site.film("A road.")
    video = Video()
    worker = site.worker(video, patience=timedelta(minutes=1))
    site.step(worker)
    video.answers = [ProviderJob(id="x", state="running")] * 15
    site.finish(worker)
    job = site.job()
    assert (job.status, job.attempt) == (JobStatus.SUCCEEDED, 2)
    assert job.retry is not None
    assert job.retry.last_error == "no clip after 1 minutes"
    assert video.submitted.total() == 1
    assert "render_followed" in site.events(run)


# A person has to take over


def test_a_blocked_scene_needs_a_person_and_the_others_are_kept(site: Site) -> None:
    run, video = (
        site.film("A road.", "A [blocked] shop.", "A hill."),
        Video(blocked=MockFailure(KIND.CONTENT_MODERATION, "poll")),
    )
    worker = site.worker(video)
    site.finish(worker, "job-s01")
    assert site.finish(worker, "job-s02").status is JobStatus.HUMAN_TAKEOVER
    stopped = site.store.get_run(run.id)
    assert (stopped.status, stopped.outcome) == (RunStatus.HUMAN_TAKEOVER, OutcomePath.HUMAN_TAKEOVER)
    assert stopped.stop_reason == f"Scene s02: {site.job('job-s02').failure.message}"  # type: ignore[union-attr]
    site.finish(worker, "job-s03")
    assert [result.scene_id for result in site.store.list_results(run.id)] == ["s01", "s03"]
    assert all(site.artifacts.exists(result.clip_key) for result in site.store.list_results(run.id))
    assert video.submitted.total() == 3
    assert site.queue.runs == []


def test_it_is_known_whether_the_provider_was_asked(site: Site) -> None:
    site.film("A road.", "A [busy] road.")
    worker = site.worker(Video(busy=MockFailure(KIND.RATE_LIMITED)))
    assert not site.job("job-s01").provider_called
    site.step(worker, "job-s01")
    site.step(worker, "job-s02")
    assert (site.job("job-s01").status, site.job("job-s01").provider_called) == (JobStatus.SUBMITTED, True)
    assert (site.job("job-s02").status, site.job("job-s02").provider_called) == (JobStatus.RETRY_SCHEDULED, True)


def test_a_model_that_cannot_be_asked_needs_a_person(site: Site) -> None:
    site.film("A road.")

    def no_key(model: VideoModelConfig) -> VideoGateway:
        raise MissingKey(model.profile, "VIDEO_API_KEY")

    job = site.finish(site.worker(no_key))
    assert job.failure is not None
    assert (job.status, job.failure.message) == (
        JobStatus.HUMAN_TAKEOVER,
        "model profile 'mock' needs the environment variable VIDEO_API_KEY",
    )
    assert not job.provider_called


# Workers come and go


def test_another_worker_goes_on_without_paying_again(site: Site) -> None:
    run, first, second = site.film("A road."), Video(), Video()
    site.step(site.worker(first))
    assert site.finish(site.worker(second)).status is JobStatus.SUCCEEDED
    assert (first.submitted.total(), second.submitted.total()) == (1, 0)
    assert len(site.store.list_results(run.id)) == 1


def test_a_worker_that_died_after_storing_the_clip_changes_nothing(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    run, video = site.film("A road."), Video()
    worker = site.worker(video)
    site.step(worker)
    with monkeypatch.context() as broken:
        broken.setattr(site.store, "update_job", lambda *_: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            site.step(worker)
    assert site.finish(worker).status is JobStatus.SUCCEEDED
    assert len(site.store.list_results(run.id)) == 1
    assert video.submitted.total() == 1


def test_a_storage_that_is_away_costs_no_attempt(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    site.film("A road.")
    worker = site.worker(Video())
    site.step(worker)

    def away(key: str, *_: object) -> None:
        raise ArtifactStoreUnavailable(f"can't store {key!r}: SlowDown")

    with monkeypatch.context() as storage:
        storage.setattr(site.artifacts, "put_file", away)
        assert site.step(worker) == TROUBLE_SECONDS
        site.now += timedelta(hours=1)
        assert site.step(worker) == 360  # each try fetches the whole clip, so they get rarer
    assert site.finish(worker).attempt == 1


def test_a_storage_that_never_takes_the_clip_needs_a_person(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    run = site.film("A road.")
    worker = site.worker(Video())
    site.step(worker)

    def refused(key: str, *_: object) -> None:
        raise ArtifactStoreUnavailable(f"can't store {key!r}: AccessDenied")

    monkeypatch.setattr(site.artifacts, "put_file", refused)
    job = site.finish(worker)
    assert job.failure is not None
    assert (job.status, job.attempt) == (JobStatus.HUMAN_TAKEOVER, 1)
    assert job.failure.message.startswith("its clip can't be stored since 6 hours: can't store")
    assert site.store.get_run(run.id).status is RunStatus.HUMAN_TAKEOVER


def test_a_database_that_starts_again_does_not_lose_a_job_that_is_paid(
    site: Site, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    site.film("A road.")
    video, save, broken = Video(), site.store.update_job, iter([True, True])

    def update_job(job: RenderJob, step: Step, *, before_order: bool = False) -> RenderJob:
        if not before_order and next(broken, False):
            raise OperationalError("UPDATE", {}, ConnectionError())
        return save(job, step, before_order=before_order)

    monkeypatch.setattr(render_service, "SAVE_PAUSES", (0, 0))
    monkeypatch.setattr(site.store, "update_job", update_job)
    assert site.finish(site.worker(video)).status is JobStatus.SUCCEEDED
    assert video.submitted.total() == 1
    assert f"job-s01 is 'mock-8-1280x720-{site.job().idempotency_key}' at the provider" in caplog.text


def test_an_old_message_and_a_cancelled_run_do_nothing(site: Site) -> None:
    run, video = site.film("A [bad] road.", "A shop."), Video(bad=MockFailure(KIND.RATE_LIMITED))
    worker = site.worker(video)
    site.step(worker)
    assert site.step(worker, attempt=1) is None
    assert video.submitted.total() == 1
    site.store.transition(run.id, RunStatus.CANCELLED, STEP)
    for job_id in ("job-s01", "job-s02"):
        assert site.step(worker, job_id) is None
        assert site.job(job_id).status is JobStatus.CANCELLED
    assert video.submitted.total() == 1


def test_the_slower_of_two_workers_gives_way(site: Site) -> None:
    site.film("A road.")

    class Slow(Video):
        async def submit(self, request: VideoRequest) -> ProviderJob:
            site.store.update_job(evolve(site.job(), status=JobStatus.SUBMITTED, provider_job_id="theirs"), STEP)
            return await super().submit(request)

    assert site.step(site.worker(Slow())) is None
    assert site.job().provider_job_id == "theirs"


@pytest.mark.parametrize("keeps", [True, False])
@pytest.mark.parametrize("trouble", [{}, {"busy": MockFailure(KIND.RATE_LIMITED)}])
def test_a_cancel_during_an_order_is_final(
    site: Site, monkeypatch: pytest.MonkeyPatch, keeps: bool, trouble: dict[str, MockFailure]
) -> None:
    run = site.film("A [busy] road.", video_model=make_video_model(keeps_idempotency_key=keeps))
    video = Video(**trouble)
    worker = site.worker(video)
    if trouble:  # the cancel comes before the second order
        site.now += timedelta(seconds=site.step(worker) or 60)
    sent = video.submitted.total()
    ask = worker._request

    async def cancelled_meanwhile(job: RenderJob) -> VideoRequest:
        site.store.transition(run.id, RunStatus.CANCELLED, STEP)
        return await ask(job)

    monkeypatch.setattr(worker, "_request", cancelled_meanwhile)
    assert site.step(worker) is None
    assert (video.submitted.total(), video.billed) == (sent, [])
    assert (site.job().status, site.job().order_open) == (JobStatus.CANCELLED, False)
    assert site.job().provider_called is bool(trouble)
    assert site.events(run)[-2:] == ["prepared", "render_cancelled"]  # the cancel of the run, then its job


# A provider that bills every order, whatever its key

FORGETS = make_video_model(keeps_idempotency_key=False)
LOST = MockFailure(KIND.TIMEOUT, "answer")


def test_lost_answer_without_key_provider_takes_over_and_keeps_finished_clips(site: Site) -> None:
    run, video = site.film("A [bad] road.", "A hill.", video_model=FORGETS), Video(bad=LOST)
    worker = site.worker(video)
    site.finish(worker, "job-s02")
    clips = site.store.list_results(run.id)
    job = site.finish(worker)
    assert job.failure is not None
    assert (job.status, job.failure.kind) == (JobStatus.HUMAN_TAKEOVER, KIND.ANSWER_LOST)
    assert job.failure.message.endswith("timeout, so the clip may be ordered and paid already")
    assert (job.provider_called, job.order_open, job.retry) == (True, False, None)
    assert video.submitted[job.idempotency_key] == 1
    assert site.queue.renders == []
    assert site.events(run)[-3:] == ["render_ordered", "human_takeover", "human_takeover"]  # the job, then its run
    assert [result.scene_id for result in clips] == ["s02"]
    assert site.store.list_results(run.id) == clips
    assert site.store.get_run(run.id).status is RunStatus.HUMAN_TAKEOVER


def test_order_open_waits_then_takes_over_without_second_order(site: Site) -> None:
    """A worker has sent the order, and died before it could save the answer."""
    run = site.film("A road.", video_model=FORGETS)

    class Dies(Video):
        async def submit(self, request: VideoRequest) -> ProviderJob:
            await super().submit(request)
            raise SystemExit

    first, second = Dies(), Video()
    with pytest.raises(SystemExit):
        site.step(site.worker(first))
    worker = site.worker(second)
    site.now += ORDER_PATIENCE - timedelta(minutes=1)
    assert site.step(worker) == 60
    assert site.job().status is JobStatus.PENDING
    site.now += timedelta(minutes=1)
    assert site.step(worker) is None
    job = site.job()
    assert job.failure is not None
    assert (job.status, job.failure.kind, job.order_open) == (JobStatus.HUMAN_TAKEOVER, KIND.ANSWER_LOST, False)
    assert (first.submitted.total(), second.submitted.total()) == (1, 0)
    assert site.events(run)[:2] == ["render_ordered", "human_takeover"]


@pytest.mark.parametrize("keeps", [True, False])
def test_an_order_is_saved_before_it_is_sent_and_stays_open_only_without_a_key(site: Site, keeps: bool) -> None:
    run = site.film("A road.", video_model=make_video_model(keeps_idempotency_key=keeps))
    during: list[RenderJob] = []

    class Looks(Video):
        async def submit(self, request: VideoRequest) -> ProviderJob:
            during.append(site.job())
            return await super().submit(request)

    site.step(site.worker(Looks()))
    assert [(job.order_open, job.provider_called) for job in during] == [(not keeps, True)]
    assert site.events(run) == ["render_ordered", "render_submitted"]
    job = site.job()  # and the answer closes it
    assert (job.status, job.order_open, job.provider_job_id is None) == (JobStatus.SUBMITTED, False, False)


def test_an_open_order_is_told_of_even_when_its_provider_is_gone(site: Site) -> None:
    """Whoever only heard of the missing key would add it, order again and pay twice."""
    site.film("A road.", video_model=FORGETS)

    class Dies(Video):
        async def submit(self, request: VideoRequest) -> ProviderJob:
            await super().submit(request)
            raise SystemExit

    with pytest.raises(SystemExit):
        site.step(site.worker(Dies()))

    def gone(model: VideoModelConfig) -> VideoGateway:
        raise MissingKey(model.profile, "VIDEO_API_KEY")

    worker = site.worker(gone)
    assert site.step(worker) == ORDER_PATIENCE.total_seconds()
    site.now += ORDER_PATIENCE
    site.step(worker)
    failure = site.job().failure
    assert failure is not None
    assert failure.kind is KIND.ANSWER_LOST


def test_two_workers_with_one_message_order_once(site: Site) -> None:
    site.film("A road.", video_model=FORGETS)
    slower = Video()

    class Faster(Video):
        async def submit(self, request: VideoRequest) -> ProviderJob:
            assert await site.worker(slower).render_scene("job-s01", 1) == ORDER_PATIENCE.total_seconds()
            return await super().submit(request)

    faster = Faster()
    assert site.finish(site.worker(faster)).status is JobStatus.SUCCEEDED
    assert (faster.submitted.total(), slower.submitted.total()) == (1, 0)


def test_busy_refusal_retries_same_key_and_clears_order_open(site: Site) -> None:
    run = site.film("A [bad] road.", video_model=FORGETS)
    video = Video(bad=MockFailure(KIND.RATE_LIMITED))
    worker, key = site.worker(video), site.job().idempotency_key
    site.step(worker)
    assert (site.job().status, site.job().order_open) == (JobStatus.RETRY_SCHEDULED, False)
    assert site.events(run) == ["render_ordered", "retry_with_same_idempotency_key"]
    assert site.finish(worker).status is JobStatus.SUCCEEDED
    assert video.submitted == {key: 2}
    assert video.billed == [key]


def test_key_provider_lost_answer_retries_same_key(site: Site) -> None:
    site.film("A [bad] road.")
    video = Video(bad=LOST)
    worker, key = site.worker(video), site.job().idempotency_key
    site.step(worker)
    assert (site.job().status, site.job().order_open) == (JobStatus.RETRY_SCHEDULED, False)
    assert site.finish(worker).status is JobStatus.SUCCEEDED
    assert video.submitted == {key: 2}
    assert video.billed == [key]


def test_non_lost_non_transient_without_key_uses_existing_failure_and_clears_order_open(site: Site) -> None:
    site.film("A [bad] road.", video_model=FORGETS)
    job = site.finish(site.worker(Video(bad=MockFailure(KIND.PROVIDER_REJECTED))))
    assert job.failure is not None
    assert (job.status, job.failure.kind) == (JobStatus.HUMAN_TAKEOVER, KIND.PROVIDER_REJECTED)
    assert not job.order_open
