"""HTTP request schema and a reproducible Swagger example."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.ingestion import IngestionResult, ProcessingConfig, SourceDocument, ingest

EXAMPLE = {
    "source_id": "cricket-001",
    "source_ref": "practice-notes",
    "page_number": 1,
    "title": "Calling",
    "text": "Call early.\r\n\r\nRun   hard.",
    "config": {"max_chunk_chars": 600, "overlap_chars": 100},
}


class PreviewRequest(SourceDocument):
    model_config = ConfigDict(json_schema_extra={"examples": [EXAMPLE]})
    config: ProcessingConfig = Field(default_factory=ProcessingConfig)


def _response_example(schema: dict) -> None:
    # Only run when generating the schema. Keep the example tied to the actual algorithm.
    sample = PreviewRequest.model_validate(EXAMPLE)
    schema["example"] = ingest(sample, sample.config).model_dump(mode="json")


PreviewResponse = Annotated[IngestionResult, Field(json_schema_extra=_response_example)]


class PreviewFailure(BaseModel):
    detail: str
