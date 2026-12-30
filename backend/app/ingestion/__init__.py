"""Public Python interface to the plain-text ingestion pipeline."""

from .documents import IngestionError, IngestionResult, ProcessingConfig, SourceDocument
from .pipeline import ingest, ingest_collection

__all__ = [
    "IngestionError",
    "IngestionResult",
    "ProcessingConfig",
    "SourceDocument",
    "ingest",
    "ingest_collection",
]
