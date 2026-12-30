"""Bound the multipart stream before Starlette spools a file or collects form data."""

import re
from collections.abc import AsyncGenerator

from fastapi import Request
from python_multipart.multipart import parse_options_header
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect

from app.ingestion.files import FileError, FileLimits, SourceFile


class PreviewMultipart(MultiPartParser):
    def __init__(self, request: Request, limits: FileLimits) -> None:
        self.limits = limits
        self.complete = False
        self.header_bytes = 0
        self.file_bytes = 0
        super().__init__(
            request.headers,
            self.bounded_stream(request),
            max_files=1,
            max_fields=4,
            max_part_size=1024,
        )

    async def bounded_stream(self, request: Request) -> AsyncGenerator[bytes, None]:
        total = 0
        async for chunk in request.stream():
            total += len(chunk)
            if total > self.limits.max_request_bytes:
                raise FileError("REQUEST_TOO_LARGE", "The multipart request is too large.")
            yield chunk
        # python-multipart can finalize an unfinished part. Raise inside parse()
        # so Starlette closes every spool, including a partially written one.
        if not self.complete:
            raise MultiPartException("Incomplete multipart request")

    def on_end(self) -> None:
        self.complete = True

    def _check_headers(self, size: int) -> None:
        self.header_bytes += size
        if self.header_bytes > 8192:
            raise MultiPartException("Too much header data")

    def on_header_field(self, data: bytes, start: int, end: int) -> None:
        self._check_headers(end - start)
        super().on_header_field(data, start, end)

    def on_header_value(self, data: bytes, start: int, end: int) -> None:
        self._check_headers(end - start)
        super().on_header_value(data, start, end)

    def on_headers_finished(self) -> None:
        # Reject paths before the multipart library strips legacy Windows paths.
        disposition = self._current_part.content_disposition or b""
        headers = [name for name, _ in self._current_part.item_headers]
        if headers.count(b"content-disposition") != 1 or headers.count(b"content-type") > 1:
            raise MultiPartException("Missing or repeated part header")
        if b"\\" in disposition or b"/" in disposition:
            raise FileError("INVALID_FILENAME", "Use a plain filename without paths.")
        if not disposition.lower().startswith(b"form-data;"):
            raise MultiPartException("Invalid disposition")
        super().on_headers_finished()

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        if self._current_part.file is not None:
            self.file_bytes += end - start
            if self.file_bytes > self.limits.max_file_bytes:
                raise FileError("FILE_TOO_LARGE", "The file exceeds the byte limit.")
        super().on_part_data(data, start, end)


async def read_upload(request: Request, limits: FileLimits) -> tuple[SourceFile, dict[str, str]]:
    length = request.headers.get("content-length")
    if length is not None:
        if not re.fullmatch("[0-9]{1,20}", length):
            raise FileError("INVALID_MULTIPART", "Invalid request length.")
        if int(length) > limits.max_request_bytes:
            raise FileError("REQUEST_TOO_LARGE", "The multipart request is too large.")
    content_type = request.headers.get("content-type", "")
    if len(content_type) > 1024:
        raise FileError("INVALID_MULTIPART", "Invalid multipart header.")
    media, params = parse_options_header(content_type)
    if media != b"multipart/form-data":
        raise FileError("UNSUPPORTED_MEDIA_TYPE", "Send multipart/form-data.")
    if not re.fullmatch(rb"[0-9a-zA-Z'()+_,./:=? -]{1,70}", params.get(b"boundary", b"")):
        raise FileError("INVALID_MULTIPART", "Missing or invalid multipart boundary.")

    try:
        form = await PreviewMultipart(request, limits).parse()
    except (MultiPartException, ClientDisconnect):
        raise FileError("INVALID_MULTIPART", "Malformed or incomplete multipart upload.") from None
    try:
        if len(form) != len(form.multi_items()) or form.keys() - {
            "file",
            "title",
            "source_id",
            "max_chunk_chars",
            "overlap_chars",
        }:
            raise FileError("INVALID_MULTIPART", "Unexpected or repeated form field.")
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise FileError("MISSING_FILE", "Select one file in the file field.")
        fields = {key: value for key, value in form.items() if isinstance(value, str)}
        source = SourceFile(
            filename=upload.filename or "",
            media_type=upload.content_type,
            data=await upload.read(limits.max_file_bytes + 1),
            title=fields.pop("title", None) or None,
            source_id=fields.pop("source_id", None) or None,
        )
        return source, fields
    finally:
        await form.close()
