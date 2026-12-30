"""Stateless, page-local file preview."""

from .contracts import FileError, FileLimits, FilePreview, SourceFile
from .pipeline import ingest_file

__all__ = ["FileError", "FileLimits", "FilePreview", "SourceFile", "ingest_file"]
