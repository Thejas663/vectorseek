"""HTTP adapter for a stateless, single-file preview."""

import re

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.ingestion import ProcessingConfig
from app.ingestion.documents import Contract
from app.ingestion.files import FileError, FileLimits, FilePreview, SourceFile, ingest_file

from .uploads import read_upload


class FileFailure(Contract):
    code: str
    message: str


def _error(status: int, code: str, message: str) -> Response:
    failure = FileFailure(code=code, message=message)
    return JSONResponse(
        failure.model_dump(), status_code=status, headers={"Cache-Control": "no-store"}
    )


def upload_config(fields: dict[str, str]) -> ProcessingConfig:
    if not all(re.fullmatch(r"[0-9]{1,4}", value) for value in fields.values()):
        raise FileError("INVALID_CONFIG", "Use whole numbers for chunk size and overlap.")
    try:
        return ProcessingConfig.model_validate({k: int(v) for k, v in fields.items()})
    except ValidationError:
        raise FileError(
            "INVALID_CONFIG", "Use a chunk size of 1 to 4096 and overlap of at most half."
        ) from None


def _render(source: SourceFile, fields: dict[str, str], limits: FileLimits) -> Response:
    result = ingest_file(source, upload_config(fields), limits)
    body = result.model_dump_json().encode("utf-8")
    if len(body) > limits.max_response_bytes:
        raise FileError("RESPONSE_LIMIT_EXCEEDED", "The preview exceeds the JSON byte limit.")
    return Response(body, media_type="application/json", headers={"Cache-Control": "no-store"})


# The route consumes the stream directly. Document the same fields for Swagger's file picker.
FORM_SCHEMA = {
    "type": "object",
    "required": ["file"],
    "additionalProperties": False,
    "properties": {
        "file": {"type": "string", "format": "binary", "description": "PDF, UTF-8 TXT or Markdown"},
        "source_id": {
            "type": "string",
            "example": "",
            "maxLength": 128,
            "description": "Stable caller key, e.g. drills-week-1. Leave empty for byte identity.",
        },
        "title": {
            "type": "string",
            "example": "",
            "maxLength": 200,
            "description": "Display title. Leave empty for the filename.",
        },
        **ProcessingConfig.model_json_schema()["properties"],
    },
}

router = APIRouter()


@router.post(
    "/ingestion/preview-file",
    tags=["Ingestion"],
    summary="Preview a local document with page-level source offsets",
    response_model=FilePreview,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {"schema": FORM_SCHEMA},
            },
        }
    },
    responses={
        400: {"model": FileFailure, "description": "Malformed upload or missing file"},
        413: {"model": FileFailure, "description": "File or request exceeds byte limit"},
        415: {"model": FileFailure, "description": "Unsupported or inconsistent format"},
        422: {
            "model": FileFailure,
            "description": "Invalid metadata, content, limits or config",
            "content": {
                "application/json": {
                    "example": {
                        "code": "NO_EXTRACTABLE_TEXT",
                        "message": "No extractable text. OCR is unavailable.",
                    }
                }
            },
        },
        503: {"model": FileFailure, "description": "All local preview slots are occupied"},
    },
)
async def preview_file(request: Request) -> Response:
    """Select one file (up to 5 MiB and 30 pages by default). No storage or OCR.

    For example, use 300 characters with 50 overlap. Overlap cannot exceed half
    the window. Page numbers start at one. Slice each page's extracted_text with
    [source_start, source_end) in Unicode code points. Check warnings for empty pages.
    """
    slots = request.app.state.file_slots
    limits = request.app.state.file_limits
    if slots.locked():
        return _error(503, "EXTRACTION_BUSY", "A preview is in progress. Try again shortly.")
    async with slots:
        try:
            source, fields = await read_upload(request, limits)
            return await run_in_threadpool(_render, source, fields, limits)
        except FileError as exc:
            status = {
                "MISSING_FILE": 400,
                "INVALID_MULTIPART": 400,
                "REQUEST_TOO_LARGE": 413,
                "FILE_TOO_LARGE": 413,
                "UNSUPPORTED_MEDIA_TYPE": 415,
                "UNSUPPORTED_FILE_TYPE": 415,
            }.get(exc.code, 422)
            return _error(status, exc.code, str(exc))
        except ValidationError:
            return _error(422, "INVALID_METADATA", "Use a valid single-line title and source ID.")
        except OSError:
            return _error(400, "UNREADABLE_UPLOAD", "The upload could not be read.")
