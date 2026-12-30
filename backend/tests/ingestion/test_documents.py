import pytest
from pydantic import ValidationError

from app.ingestion import ProcessingConfig, SourceDocument
from app.ingestion.documents import MAX_CHUNK_CHARS, MAX_TEXT_CHARS


@pytest.mark.parametrize(
    "bad",
    [
        {"title": " "},
        {"title": "hidden\tline"},
        {"text": ""},
        {"text": "\ufeff \t\r\n"},
        {"text": "unwanted\x00control"},
        {"text": "\x85"},
        {"text": "\ud800"},
        {"text": "stray\ufeffmark"},
        {"text": "x" * (MAX_TEXT_CHARS + 1)},
        {"text": b"bytes"},
        {"page_number": 0},
        {"page_number": True},
        {"source_id": " trailing "},
        {"source_ref": "bad\nref"},
        {"source_type": "pdf"},
    ],
    ids=[
        "blank-title",
        "tab-in-title",
        "empty",
        "blank",
        "nul",
        "c1",
        "surrogate",
        "bom",
        "oversize",
        "bytes",
        "page-zero",
        "bool-page",
        "source-key",
        "reference",
        "file",
    ],
)
def test_source_validation(bad: dict) -> None:
    with pytest.raises(ValidationError) as error:
        SourceDocument.model_validate({"title": "Notes", "text": "Play straight."} | bad)
    assert error.value.errors()[0]["loc"] == (next(iter(bad)),)


@pytest.mark.parametrize(
    ("size", "overlap"),
    [
        (0, 0),
        (-1, 0),
        (10, -1),
        (10, 10),
        (10, 11),
        (10, 6),
        (True, 0),
        ("100", 10),
        (5, 1.0),
        (MAX_CHUNK_CHARS + 1, 0),
    ],
)
def test_strict_window_limits(size: object, overlap: object) -> None:
    with pytest.raises(ValidationError):
        ProcessingConfig(max_chunk_chars=size, overlap_chars=overlap)


def test_inputs_are_immutable_and_validation_messages_hide_raw_values() -> None:
    source = SourceDocument(title="Log", text="Sensitive note")
    with pytest.raises(ValidationError):
        source.text = "Replacement"
    with pytest.raises(ValidationError) as failure:
        SourceDocument(title="Log", text="Sensitive note\x00")
    assert "Sensitive note" not in str(failure.value)
    assert "Sensitive note" not in repr(source)
