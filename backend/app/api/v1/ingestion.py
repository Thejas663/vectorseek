from collections.abc import Awaitable, Callable

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute

from app.ingestion import IngestionError, ProcessingConfig, ingest
from app.schemas.ingestion import PreviewFailure, PreviewRequest, PreviewResponse

MAX_REQUEST_BYTES = 512 * 1024


class PreviewRoute(APIRoute):
    """Check media type before parsing and keep document data out of validation errors."""

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def guarded(request: Request) -> Response:
            media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
            if media_type != "application/json":
                raise HTTPException(415, "Send a JSON document with Content-Type application/json")
            try:
                return await handler(request)
            except RequestValidationError as exc:
                error = exc.errors()[0]
                if error["type"] == "json_invalid":
                    raise HTTPException(400, "Malformed JSON") from None
                # The original input and unknown field names may contain private text.
                fields = PreviewRequest.model_fields.keys() | ProcessingConfig.model_fields.keys()
                location = ".".join(key for key in error["loc"] if key in fields) or "body"
                raise HTTPException(422, f"{location}: {error['msg']}") from None

        return guarded


router = APIRouter(route_class=PreviewRoute)


@router.post(
    "/ingestion/preview",
    tags=["Ingestion"],
    summary="Preview plain-text passages without storing the document",
    max_body_size=MAX_REQUEST_BYTES,
    responses={
        400: {"model": PreviewFailure, "description": "Malformed JSON"},
        413: {"description": "Request exceeds 512 KiB"},
        415: {"model": PreviewFailure, "description": "Expected application/json"},
        422: {"model": PreviewFailure, "description": "Invalid document, config or expansion"},
    },
)
def preview(document: PreviewRequest) -> PreviewResponse:
    """Return ordered passages and zero-based, half-open Unicode code-point offsets.

    Use source_start and source_end on the original text. Overlap is an upper bound
    and must be at most half the window. Each request is independent.
    """
    try:
        return ingest(document, document.config)
    except IngestionError as exc:
        raise HTTPException(422, f"{exc.code}: {exc}") from exc
