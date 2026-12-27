"""Every refusal has one shape, and says nothing about the inside of the studio."""

import logging
from collections.abc import Callable
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from studio.artifacts import ArtifactStoreUnavailable
from studio.domain import DomainModel, EditRefused, InvalidTransition, Text, storable
from studio.gateways.catalog import UnknownProfile
from studio.graph.service import NothingChanged, PolicyDenied
from studio.store.run_store import AlreadyRecorded, NotStuck, RecordNotFound, RunNotFound, StaleReview

log = logging.getLogger(__name__)


class ApiError(DomainModel):
    code: Text
    message: Text
    field: str | None = None


class Refusal(Exception):
    """Raised by a route: the request can't be done, and this is why."""

    def __init__(self, status: HTTPStatus, code: str, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.field = field


def add_error_handlers(app: FastAPI) -> None:
    def refuse(kind: type[Exception], status: HTTPStatus, code: str) -> None:
        app.add_exception_handler(kind, lambda _, error: answer_with(status, code, str(error)))

    refuse(RunNotFound, HTTPStatus.NOT_FOUND, "run_not_found")
    refuse(RecordNotFound, HTTPStatus.NOT_FOUND, "not_found")
    refuse(AlreadyRecorded, HTTPStatus.CONFLICT, "review_conflict")
    refuse(StaleReview, HTTPStatus.CONFLICT, "stale_script")
    refuse(NotStuck, HTTPStatus.CONFLICT, "not_stuck")
    refuse(InvalidTransition, HTTPStatus.CONFLICT, "run_is_over")
    refuse(NothingChanged, HTTPStatus.UNPROCESSABLE_ENTITY, "nothing_changed")
    refuse(PolicyDenied, HTTPStatus.UNPROCESSABLE_ENTITY, "policy_denied")
    refuse(EditRefused, HTTPStatus.UNPROCESSABLE_ENTITY, "edit_refused")
    refuse(UnknownProfile, HTTPStatus.UNPROCESSABLE_ENTITY, "unknown_model")
    app.add_exception_handler(
        Refusal, _handler(Refusal, lambda error: answer_with(error.status, error.code, str(error), error.field))
    )
    app.add_exception_handler(RequestValidationError, _handler(RequestValidationError, _invalid))
    app.add_exception_handler(HTTPException, _handler(HTTPException, _http))
    app.add_exception_handler(ArtifactStoreUnavailable, _storage_down)
    app.add_exception_handler(Exception, _unexpected)


def _handler[E: Exception](
    kind: type[E], answer: Callable[[E], JSONResponse]
) -> Callable[[Request, Exception], JSONResponse]:
    def handle(_: Request, error: Exception) -> JSONResponse:
        if not isinstance(error, kind):
            raise TypeError(f"not a {kind.__name__}") from error
        return answer(error)

    return handle


def _invalid(error: RequestValidationError) -> JSONResponse:
    first = error.errors()[0]
    field = ".".join(str(part) for part in first["loc"][1:]) or None
    message = first["msg"].removeprefix("Value error, ")
    return answer_with(HTTPStatus.UNPROCESSABLE_ENTITY, "invalid_request", message, field)


def _http(error: HTTPException) -> JSONResponse:
    status = HTTPStatus(error.status_code)
    answer = answer_with(status, status.name.lower(), error.detail or status.phrase)
    answer.headers.update(error.headers or {})
    return answer


def _storage_down(request: Request, error: Exception) -> JSONResponse:
    log.warning("%s %s failed: %s", request.method, request.url.path, error)
    message = "the artifact store doesn't answer; try again later"
    return answer_with(HTTPStatus.SERVICE_UNAVAILABLE, "storage_unavailable", message)


def _unexpected(request: Request, error: Exception) -> JSONResponse:
    log.error("%s %s failed", request.method, request.url.path, exc_info=error)
    message = "something went wrong on our side"
    return answer_with(HTTPStatus.INTERNAL_SERVER_ERROR, "internal_error", message)


def answer_with(status: HTTPStatus, code: str, message: str, field: str | None = None) -> JSONResponse:
    """The message can repeat what was sent, whatever that was."""
    error = ApiError(code=code, message=storable(message), field=None if field is None else storable(field))
    return JSONResponse(error.model_dump(mode="json"), status)
