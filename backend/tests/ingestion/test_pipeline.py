import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.ingestion import (
    IngestionError,
    ProcessingConfig,
    SourceDocument,
    ingest,
    ingest_collection,
)
from app.ingestion.documents import MAX_DOCUMENTS, MAX_TEXT_CHARS

BACKEND = Path(__file__).resolve().parents[2]


def test_content_identity_and_processing_are_independent() -> None:
    def source(text: str, key: str) -> SourceDocument:
        return SourceDocument(title="Practice", text=text, source_id=key)

    original = source("A  B", "a")
    first = ingest(original)
    other = ingest(source(original.text, "b"))
    edit = ingest(source("A B", "a"))
    changed = ingest(original, ProcessingConfig(overlap_chars=0))
    assert first == ingest(original)
    assert first.revision == hashlib.sha256(b"A  B").hexdigest() == other.revision
    assert first.document_id == edit.document_id == changed.document_id != other.document_id
    assert first.revision != edit.revision
    assert first.config.version != changed.config.version
    assert len({r.passages[0].passage_id for r in (first, other, edit, changed)}) == 4


def test_reference_page_and_anonymous_fallbacks() -> None:
    def run(text: str, ref: str | None, page: int = 1):
        return ingest(SourceDocument(title="Bat", text=text, source_ref=ref, page_number=page))

    first = run("a", "book")
    assert first.document_id == run("b", "book").document_id
    assert first.document_id != run("a", "other").document_id
    second = run("a", "book", 2)
    assert second.document_id != first.document_id
    assert second.passages[0].page_number == 2
    assert run("a", None).document_id != run("b", None).document_id
    assert run("a", None).warnings[0].code == "anonymous_source"


def test_separate_interpreters_produce_identical_json() -> None:
    program = """
import sys
from app.ingestion import SourceDocument, ingest
assert "fastapi" not in sys.modules
print(ingest(SourceDocument(title="🏏", text="ಕನ್ನಡ हिंदी " * 100)).model_dump_json())
"""
    outputs = [
        subprocess.check_output(
            [sys.executable, "-c", program],
            env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONUTF8": "1"},
            cwd=BACKEND,
        )
        for seed in ("1", "2849")
    ]
    assert outputs[0] == outputs[1]


def test_batch_retains_duplicate_metadata_and_every_distinct_revision() -> None:
    a = SourceDocument(source_id="book", title="Play", text="Duck")
    alias = SourceDocument(source_id="book", title="Alias", text="Duck", source_ref="notes")
    update = SourceDocument(source_id="book", title="Play", text="Drive")
    other = SourceDocument(source_id="other", title="Play", text="Duck")
    entries = ingest_collection([a, alias, update, other, a, update])
    assert [item.status for item in entries] == [
        "accepted",
        "duplicate",
        "new_revision",
        "accepted",
        "duplicate",
        "duplicate",
    ]
    assert entries[1].source == alias and entries[1].result is None
    assert entries[1].duplicate_of == entries[4].duplicate_of == 0
    assert entries[5].duplicate_of == 2
    assert entries[0].result == ingest(a)
    assert entries[2].result == ingest(update)
    assert ingest_collection([alias])[0].status == "accepted"


def test_failed_batch_does_not_change_earlier_results() -> None:
    source = SourceDocument(title="Test", text="bat")
    previous = ingest_collection([source])
    big = SourceDocument(title="Big", text="A" * MAX_TEXT_CHARS)
    for inputs in ([source] * (MAX_DOCUMENTS + 1), [big] * 6):
        with pytest.raises(IngestionError, match="Collection"):
            ingest_collection(inputs)
    with pytest.raises(IngestionError, match="passages"):
        ingest_collection([source, big], ProcessingConfig(max_chunk_chars=4, overlap_chars=0))
    assert previous == ingest_collection([source])
