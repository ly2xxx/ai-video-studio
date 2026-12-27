"""The routes. Handlers are plain functions, so FastAPI runs them in threads and a slow database blocks nobody else."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, File, Form, Query, Response, UploadFile

from studio.api.access import Actor, TokenCheck, describe_token
from studio.api.errors import ApiError, Refusal, add_error_handlers
from studio.api.uploads import BodyLimit, read_sources
from studio.api.views import AuditTrail, Health, RunPage, RunView
from studio.container import Container
from studio.domain import FilmRun, FilmScript, ReviewCommand, ScriptVersion, Text
from studio.gateways.catalog import ModelChoices
from studio.graph.service import NewRun


def create_app(container: Container) -> FastAPI:
    app = FastAPI(title="AI Video Studio", version="1", responses={"default": {"model": ApiError}})
    app.add_middleware(BodyLimit)
    app.add_middleware(TokenCheck, expected=container.settings.api_token)  # the last one is asked first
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
        run = store.get_run(run_id)
        return RunView(
            run=run,
            script=None if run.script_version is None else store.get_script(run_id, run.script_version),
            policy=store.latest_policy(run_id),
            approval=store.latest_approval(run_id),
            jobs=store.list_jobs(run_id),
        )

    @router.get("/runs/{run_id}/scripts/{version}")
    def show_script(run_id: Text, version: ScriptVersion) -> FilmScript:
        return store.get_script(run_id, version)

    @router.post("/runs/{run_id}/review", status_code=HTTPStatus.ACCEPTED)
    def review_script(run_id: Text, command: ReviewCommand, actor: Actor) -> Response:
        service.review(run_id, command, actor)
        return Response(status_code=HTTPStatus.ACCEPTED)

    @router.get("/runs/{run_id}/audit")
    def show_audit(run_id: Text) -> AuditTrail:
        store.get_run(run_id)
        return AuditTrail(events=store.list_events(run_id))

    return router
