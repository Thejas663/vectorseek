"""Strict PDF extraction. A parser failure invalidates the entire preview."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from io import BytesIO
from threading import get_ident

import pypdf
from pypdf.errors import DependencyError, FileNotDecryptedError, WrongPasswordError

from .contracts import FileError, FileLimits

PDF_VERSION = f"pypdf-{pypdf.__version__}:strict-plain-v1"
_STREAM_BYTES = 8 * 1024**2
_PDF_POLICY = pypdf.Configuration(
    jbig2dec_binary=None,
    page_tree_maximum_entries=256,
    page_tree_maximum_page_entries=20_000,
    xform_maximum_invocations_per_extraction=512,
    stream_parsing_work_maximum_count=500_000,
    stream_decoding_work_maximum_length=4 * _STREAM_BYTES,
    array_based_stream_maximum_output_length=_STREAM_BYTES,
    zlib_maximum_output_length=_STREAM_BYTES,
    lzw_maximum_output_length=_STREAM_BYTES,
    brotli_maximum_output_length=_STREAM_BYTES,
    run_length_maximum_output_length=_STREAM_BYTES,
    ascii85_maximum_output_length=_STREAM_BYTES,
    image_maximum_buffer_size=_STREAM_BYTES,
    jbig2_maximum_output_length=_STREAM_BYTES,
)


class _ParserDiagnostics(logging.Handler):
    """Even strict mode can warn and skip an unreadable form object."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.worker = get_ident()
        self.incomplete = False

    def emit(self, record: logging.LogRecord) -> None:
        if record.thread == self.worker:
            self.incomplete = True
            # Scrub operands and exceptions before propagation to application logs.
            record.msg = "PDF parser reported a problem during preview."
            record.args = ()
            record.exc_info = record.exc_text = None


@contextmanager
def _require_clean_parse() -> Iterator[None]:
    logger = logging.getLogger("pypdf")
    diagnostics = _ParserDiagnostics()
    logger.addHandler(diagnostics)
    try:
        yield
        if diagnostics.incomplete:
            raise FileError("INVALID_PDF", "PDF extraction may be incomplete.")
    finally:
        logger.removeHandler(diagnostics)
        diagnostics.close()


def pdf_pages(data: bytes, limits: FileLimits) -> tuple[str, ...]:
    if not data.rstrip().endswith(b"%%EOF"):
        raise FileError("INVALID_PDF", "The PDF is incomplete or malformed.")
    try:
        with (
            _require_clean_parse(),
            pypdf.apply_configuration(_PDF_POLICY),
            BytesIO(data) as stream,
            pypdf.PdfReader(
                stream,
                strict=True,
                xref_stream_maximum_entries=100_000,
                xref_rebuild_maximum_entries=100_000,
            ) as reader,
        ):
            if reader.is_encrypted:
                raise FileError("ENCRYPTED_PDF", "Encrypted PDFs are unsupported.")
            declared = reader.root_object["/Pages"]["/Count"]
            if declared > limits.max_pages:
                raise FileError("PAGE_LIMIT_EXCEEDED", "Too many physical pages.")
            # A damaged page tree may cause a parser to skip a child. Do not
            # return misleading physical page numbers in that case.
            if declared != len(reader.pages) or declared < 1:
                raise FileError("INVALID_PDF", "The PDF page count could not be verified.")

            pages: list[str] = []
            total = 0
            for page in reader.pages:
                text = page.extract_text(extraction_mode="plain")
                total += len(text)
                if len(text) > limits.max_page_chars or total > limits.max_total_chars:
                    raise FileError("EXTRACTED_TEXT_LIMIT_EXCEEDED", "Too much extracted text.")
                pages.append(text)
            return tuple(pages)
    except FileError:
        raise
    except (FileNotDecryptedError, WrongPasswordError, DependencyError):
        raise FileError("ENCRYPTED_PDF", "Encrypted PDFs are unsupported.") from None
    except Exception:
        # Parsers can raise arbitrary exceptions, sometimes with document data.
        raise FileError("INVALID_PDF", "The complete PDF could not be read safely.") from None
