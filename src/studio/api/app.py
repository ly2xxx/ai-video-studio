"""The routes. Handlers are plain functions, so FastAPI runs them in threads and a slow database blocks nobody else."""

from datetime import timedelta
from functools import partial
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, File, Form, Query, Response, UploadFile

from studio.api.access import Actor, KnownHostsOnly, OwnPagesOnly, TokenCheck, describe_token
from studio.api.errors import ApiError, Refusal, add_error_handlers
from studio.api.uploads import BodyLimit, read_sources
from studio.api.views import AuditTrail, FilmLinks, Health, ResumeScene, RunPage, RunView
from studio.artifacts import captions_key, film_key
from studio.container import Container
from studio.domain import FilmRun, FilmScript, ReviewCommand, ScriptVersion, Text, newest_jobs, next_step, utc_now
from studio.gateways.catalog import ModelChoices
from studio.graph.service import NewRun, SceneChange
from studio.rag.stores import vector_table
from studio.steps import RunSteps, build_run_steps
from studio.telemetry.run_spans import RunTrace

LINK_LASTS = timedelta(hours=1)


def create_app(container: Container) -> FastAPI:
    app = FastAPI(title="AI Video Studio", version="1", responses={"default": {"model": ApiError}})
    app.add_middleware(BodyLimit)
    app.add_middleware(TokenCheck, expected=container.settings.api_token)
    app.add_middleware(OwnPagesOnly)
    app.add_middleware(KnownHostsOnly, hosts=container.settings.allowed_hosts)  # the last one is asked first
    add_error_handlers(app)
    app.include_router(_health_routes(container))
    app.include_router(_studio_routes(container))
    return app


def _health_routes(container: Container) -> APIRouter:
    router = APIRouter(tags=["health"])

    @router.get("/healthz")
    def is_alive() -> Health:
        return Health()

    @router.get("/readyz")
    def is_ready() -> Health:
        for name, check in container.checks.items():
            try:
                check()
            except Exception as error:
                message = f"the {name} doesn't answer"
                raise Refusal(HTTPStatus.SERVICE_UNAVAILABLE, "not_ready", message) from error
        return Health()

    return router


def _studio_routes(container: Container) -> APIRouter:
    store, service, catalog = container.store, container.service, container.catalog
    router = APIRouter(prefix="/api", dependencies=[Depends(describe_token)])

    @router.get("/models")
    def list_models() -> ModelChoices:
        return catalog.choices()

    @router.post("/runs", status_code=HTTPStatus.ACCEPTED)
    def start_run(
        actor: Actor,
        brief: Annotated[Text, Form()],
        script_profile: Annotated[str, Form()],
        video_profile: Annotated[str, Form()],
        files: Annotated[list[UploadFile], File()],
        *,
        auto_approve_script: Annotated[bool, Form()] = False,
    ) -> FilmRun:
        request = NewRun(
            brief=brief,
            script_model=catalog.scripting_profile(script_profile).id,
            video_model=catalog.video_profile(video_profile).config(),
            auto_approve_script=auto_approve_script,
        )
        return service.start(request, read_sources(files), actor)

    @router.get("/runs")
    def list_runs(limit: Annotated[int, Query(ge=1, le=100)] = 20, before: Text | None = None) -> RunPage:
        return RunPage(runs=store.list_runs(limit=limit, before=before))

    @router.get("/runs/{run_id}")
    def show_run(run_id: Text) -> RunView:
        run, jobs = store.get_run(run_id), store.list_jobs(run_id)
        return RunView(
            run=run,
            script=None if run.script_version is None else store.get_script(run_id, run.script_version),
            policy=store.latest_policy(run_id),
            approval=store.latest_approval(run_id),
            jobs=newest_jobs(jobs),
            next_step=next_step(run, jobs),
        )

    @router.get("/runs/{run_id}/scripts/{version}")
    def show_script(run_id: Text, version: ScriptVersion) -> FilmScript:
        return store.get_script(run_id, version)

    @router.post("/runs/{run_id}/review", status_code=HTTPStatus.ACCEPTED)
    def review_script(run_id: Text, command: ReviewCommand, actor: Actor) -> Response:
        service.review(run_id, command, actor)
        return Response(status_code=HTTPStatus.ACCEPTED)

    @router.post("/runs/{run_id}/scenes/{scene_id}/resume", status_code=HTTPStatus.ACCEPTED)
    def resume_scene(run_id: Text, scene_id: Text, change: ResumeScene, actor: Actor) -> Response:
        chosen = None if change.video_profile is None else catalog.video_profile(change.video_profile).config()
        service.take_over(run_id, scene_id, SceneChange(prompt=change.prompt, video_model=chosen), actor)
        return Response(status_code=HTTPStatus.ACCEPTED)

    @router.post("/runs/{run_id}/cancel", status_code=HTTPStatus.ACCEPTED)
    def cancel_run(run_id: Text, actor: Actor) -> Response:
        service.cancel(run_id, actor)
        return Response(status_code=HTTPStatus.ACCEPTED)

    @router.get("/runs/{run_id}/film")
    def show_film(run_id: Text) -> FilmLinks:
        key, expires_at = film_key(run_id, _film_version(store.get_run(run_id))), utc_now() + LINK_LASTS
        link = partial(container.artifacts.presign_get, key, int(LINK_LASTS.total_seconds()))
        return FilmLinks(video_url=link(), download_url=link(save_as=f"film-{run_id}.mp4"), expires_at=expires_at)

    @router.get("/runs/{run_id}/captions", response_class=Response, responses={200: {"content": {"text/vtt": {}}}})
    def show_captions(run_id: Text) -> Response:
        """The captions themselves: a browser refuses a `<track>` from another address."""
        captions = container.artifacts.get(captions_key(run_id, _film_version(store.get_run(run_id))))
        return Response(captions, media_type="text/vtt")

    @router.get("/runs/{run_id}/audit")
    def show_audit(run_id: Text) -> AuditTrail:
        store.get_run(run_id)
        return AuditTrail(events=store.list_events(run_id))

    @router.get("/runs/{run_id}/trace")
    def show_trace(run_id: Text) -> RunTrace:
        """What the agent did so far. The last second may be missing."""
        store.get_run(run_id)
        return container.traces.trace(run_id)

    @router.get("/runs/{run_id}/steps")
    def show_steps(run_id: Text) -> RunSteps:
        """What each step changed, what its trace saw and where it all went. The last second may be missing."""
        store.get_run(run_id)
        return build_run_steps(
            run_id,
            events=store.list_events(run_id),
            scripts=store.list_scripts(run_id),  # after the events, so that no version is missing
            spans=container.traces.trace(run_id).spans,
            bookmarks=container.runner.bookmarks(run_id),
            settings=container.settings,
            vector_table_name=vector_table(catalog.embedding_profile(container.settings.embedding_profile)),
        )

    return router


def _film_version(run: FilmRun) -> int:
    if run.film_key is None or run.script_version is None:
        raise Refusal(HTTPStatus.NOT_FOUND, "no_film", f"run {run.id} has no film yet")
    return run.script_version
