"""Files from people: how many, how big, and of which kind."""

from collections.abc import Sequence
from http import HTTPStatus

from fastapi import UploadFile
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from studio.api.errors import Refusal
from studio.artifacts import source_key
from studio.graph.service import SourceFile
from studio.rag.loader import UnsupportedSource, check_type

MEGABYTE = 1024 * 1024
MOST_FILES = 20
LARGEST_FILE = 10 * MEGABYTE
LARGEST_UPLOAD = 50 * MEGABYTE
LARGEST_BODY = MEGABYTE


class BodyLimit:
    """Stops reading a request as soon as it is too long, so that nobody can fill the disk."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        kind = dict(scope["headers"]).get(b"content-type", b"")
        left = LARGEST_UPLOAD if kind.startswith(b"multipart/form-data") else LARGEST_BODY

        async def limited() -> Message:
            nonlocal left
            message = await receive()
            left -= len(message.get("body", b""))
            if left < 0:
                raise HTTPException(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "the request is too long")
            return message

        await self._app(scope, limited, send)


def read_sources(files: Sequence[UploadFile]) -> list[SourceFile]:
    if len(files) > MOST_FILES:
        raise _refusal(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "too_many_files", f"at most {MOST_FILES} files, please")
    names = [file.filename or "" for file in files]
    if len(set(names)) < len(names):
        raise _refusal(HTTPStatus.UNPROCESSABLE_ENTITY, "invalid_request", "two files have the same name")
    return [_read(name, file) for name, file in zip(names, files, strict=True)]


def _read(name: str, file: UploadFile) -> SourceFile:
    try:
        source_key("run", name)
        check_type(name)
    except UnsupportedSource as error:
        raise _refusal(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "unsupported_file", str(error)) from None
    except ValueError as error:
        raise _refusal(HTTPStatus.UNPROCESSABLE_ENTITY, "invalid_request", str(error)) from None
    if (file.size or 0) > LARGEST_FILE:
        message = f"{name}: at most {LARGEST_FILE // MEGABYTE} MB for each file, please"
        raise _refusal(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "file_too_large", message)
    return SourceFile(name=name, data=file.file.read())


def _refusal(status: HTTPStatus, code: str, message: str) -> Refusal:
    return Refusal(status, code, message, field="files")
