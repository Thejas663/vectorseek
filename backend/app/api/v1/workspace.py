"""Workspace admission, safe errors and versioned HTTP adapters."""

import asyncio
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import ValidationError

from app.core.config import API_PREFIX, Settings
from app.ingestion import IngestionError
from app.ingestion.files import FileError
from app.workspace.contracts import (
    Detail,
    Documents,
    Error,
    Evidence,
    History,
    Mutation,
    Note,
    OccurrenceRequest,
    PageContent,
    Projection,
    ProjectionRequest,
    Removed,
    SearchRequest,
    SearchResponse,
    Status,
)
from app.workspace.errors import Failure
from app.workspace.map import occurrence, project
from app.workspace.service import Workspace

from .file_preview import FORM_SCHEMA, upload_config
from .ingestion import MAX_REQUEST_BYTES
from .uploads import read_upload


def _busy():
    return Failure(503, "WORKSPACE_BUSY", "Another operation is in progress. Retry shortly.")


class Worker:
    """All DB work, parsing and native model calls share one dedicated thread."""

    def __init__(self, settings: Settings):
        self.origins = settings.cors_origins
        self.workspace = Workspace(settings.workspace_db, settings.file_limits)
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="workspace")
        self.slot = asyncio.Lock()
        self.pending = None
        self.failure = None

    async def start(self):
        try:
            await self.call(self.workspace.db.initialize)
        except Failure as exc:
            self.failure = exc.code

    async def call(self, fn, *args):
        if self.failure:
            raise Failure(503, self.failure, "Workspace startup failed. Check storage and restart.")
        # A disconnected client must not leave an unbounded executor queue.
        if self.pending is not None and not self.pending.done():
            raise _busy()
        self.pending = self.pool.submit(fn, *args)
        try:
            return await asyncio.wrap_future(self.pending)
        finally:
            if self.pending.done():
                self.pending = None

    async def close(self):
        await asyncio.to_thread(self.pool.shutdown, wait=True, cancel_futures=True)


def _error(status, code, message):
    retry = 1 if status == 503 else None
    return JSONResponse(
        Error(code=code, message=message, retry_after=retry).model_dump(),
        status_code=status,
        headers={"Retry-After": "1"} if retry else {},
    )


def _bounded_json(request: Request) -> Request:
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise Failure(415, "JSON_REQUIRED", "Send application/json.")
    length = request.headers.get("content-length")
    if length and (not re.fullmatch("[0-9]{1,20}", length) or int(length) > MAX_REQUEST_BYTES):
        raise HTTPException(413)
    remaining = MAX_REQUEST_BYTES

    async def receive():
        nonlocal remaining
        message = await request.receive()
        remaining -= len(message.get("body", b""))
        if remaining < 0:
            raise HTTPException(413)
        return message

    return Request(request.scope, receive=receive)


class WorkspaceRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request):
            worker = request.app.state.worker
            try:
                origins = request.headers.getlist("origin")
                local = request.url.hostname in ("127.0.0.1", "localhost", "testserver")
                if not local or (
                    origins
                    and (
                        len(origins) != 1
                        or origins[0] not in (*worker.origins, str(request.base_url).rstrip("/"))
                    )
                ):
                    raise Failure(403, "ORIGIN_DENIED", "Use an allowed local origin.")
                if worker.slot.locked():
                    raise _busy()
                async with worker.slot:
                    response = await handler(_bounded_json(request) if self.body_field else request)
            except Failure as exc:
                response = _error(exc.status, exc.code, str(exc))
            except RequestValidationError as exc:
                if any(
                    e["type"] == "missing" and tuple(e["loc"]) == ("header", "If-Match")
                    for e in exc.errors()
                ):
                    response = _error(
                        428, "VERSION_REQUIRED", "Supply the current ETag in If-Match."
                    )
                elif any(e["type"] == "json_invalid" for e in exc.errors()):
                    response = _error(400, "MALFORMED_JSON", "Invalid JSON.")
                else:
                    response = _error(
                        422, "INVALID_REQUEST", "Check the request fields and options."
                    )
            except HTTPException as exc:
                if exc.status_code == 413:
                    response = _error(413, "REQUEST_TOO_LARGE", "JSON exceeds 512 KiB.")
                else:
                    response = _error(400, "INVALID_BODY", "Could not parse request.")
            except IngestionError as exc:
                status = {
                    "MISSING_FILE": 400,
                    "INVALID_MULTIPART": 400,
                    "REQUEST_TOO_LARGE": 413,
                    "FILE_TOO_LARGE": 413,
                    "UNSUPPORTED_MEDIA_TYPE": 415,
                    "UNSUPPORTED_FILE_TYPE": 415,
                }.get(exc.code, 422)
                response = _error(status, exc.code, str(exc))
            except ValidationError:
                response = _error(422, "INVALID_DOCUMENT", "Check the document and its metadata.")
            except Exception:
                # Avoid logging potentially sensitive parser, driver or native exception text.
                response = _error(500, "INTERNAL_ERROR", "The workspace operation failed.")
            response.headers["Cache-Control"] = "no-store"
            return response

        return handle


router = APIRouter(
    prefix=API_PREFIX,
    route_class=WorkspaceRoute,
    tags=["Workspace"],
    responses={
        code: {"model": Error} for code in (400, 403, 404, 409, 412, 413, 415, 422, 428, 500, 503)
    },
)
Limit = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]
Match = Annotated[
    str, Header(alias="If-Match", description='Required quoted version, e.g. "1"', examples=['"1"'])
]
FORM = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    **FORM_SCHEMA,
                    "properties": {
                        k: v for k, v in FORM_SCHEMA["properties"].items() if k != "source_id"
                    },
                }
            }
        },
    }
}


def _expected(request, value):
    if len(request.headers.getlist("if-match")) != 1 or not re.fullmatch(
        '"[1-9][0-9]{0,17}"', value
    ):
        raise Failure(400, "INVALID_VERSION", "Use a single quoted positive version.")
    return int(value[1:-1])


async def _saved(request, response, uid, version, source, config):
    worker = request.app.state.worker
    result = await worker.call(worker.workspace.save, uid, version, source, config)
    response.headers["ETag"] = f'"{result.version}"'
    return result


async def _file(request, response, uid=None, version=None):
    slots = request.app.state.file_slots
    if slots.locked():
        raise _busy()
    async with slots:
        try:
            source, fields = await read_upload(request, request.app.state.file_limits)
        except OSError:
            raise FileError("UNREADABLE_UPLOAD", "The upload could not be read.") from None
        if source.source_id is not None:
            raise Failure(422, "INVALID_REQUEST", "Document IDs are assigned by the server.")
        return await _saved(request, response, uid, version, source, upload_config(fields))


@router.get("/workspace/status")
async def status(request: Request) -> Status:
    w = request.app.state.worker
    return await w.call(w.workspace.status)


@router.post("/documents", status_code=201)
async def save_note(request: Request, response: Response, note: Note) -> Mutation:
    return await _saved(request, response, None, None, note, note.config)


@router.post("/documents/file", status_code=201, openapi_extra=FORM)
async def save_file(request: Request, response: Response) -> Mutation:
    return await _file(request, response)


@router.get("/documents")
async def documents(request: Request, limit: Limit = 20, offset: Offset = 0) -> Documents:
    w = request.app.state.worker
    return await w.call(w.workspace.db.documents, limit, offset)


@router.get("/documents/{uid}")
async def detail(request: Request, response: Response, uid: str) -> Detail:
    w = request.app.state.worker
    result = await w.call(w.workspace.db.detail, uid)
    response.headers["ETag"] = f'"{result.version}"'
    return result


@router.get("/documents/{uid}/pages/{number}")
async def page(
    request: Request, uid: str, number: int, version: Annotated[int | None, Query(ge=1)] = None
) -> PageContent:
    w = request.app.state.worker
    return await w.call(w.workspace.db.page, uid, number, version)


@router.put("/documents/{uid}")
async def replace_note(
    request: Request, response: Response, uid: str, note: Note, if_match: Match
) -> Mutation:
    return await _saved(request, response, uid, _expected(request, if_match), note, note.config)


@router.put("/documents/{uid}/file", openapi_extra=FORM)
async def replace_file(request: Request, response: Response, uid: str, if_match: Match) -> Mutation:
    return await _file(request, response, uid, _expected(request, if_match))


@router.delete("/documents/{uid}")
async def delete(request: Request, uid: str, if_match: Match) -> Mutation:
    w = request.app.state.worker
    return await w.call(w.workspace.delete, uid, _expected(request, if_match))


@router.post("/search")
async def search(request: Request, options: SearchRequest) -> SearchResponse:
    """Use compare for three exact rankings at a single collection revision."""
    w = request.app.state.worker
    return await w.call(w.workspace.search, options)


@router.get("/history")
async def history(request: Request, limit: Limit = 20, offset: Offset = 0) -> History:
    w = request.app.state.worker
    return await w.call(w.workspace.db.history, limit, offset)


@router.post("/workspace/projection")
async def projection(request: Request, options: ProjectionRequest) -> Projection:
    """Project an exact snapshot, including pinned occurrences. Does not save history."""
    w = request.app.state.worker
    return await w.call(project, w.workspace, options)


@router.post("/workspace/occurrence")
async def lookup(request: Request, reference: OccurrenceRequest) -> Evidence:
    """Resolve a single map selection to versioned page evidence."""
    w = request.app.state.worker
    return await w.call(occurrence, w.workspace, reference)


@router.delete("/history/{key}")
async def forget(request: Request, key: int) -> Removed:
    w = request.app.state.worker
    if not 0 < key < 2**63:
        raise Failure(422, "INVALID_REQUEST", "Invalid history ID.")
    return await w.call(w.workspace.db.forget, key)


@router.delete("/history")
async def clear(request: Request) -> Removed:
    w = request.app.state.worker
    return await w.call(w.workspace.db.forget, None)
