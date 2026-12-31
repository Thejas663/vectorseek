"""Exercise cache invalidation and damaged artifacts with deterministic test vectors."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from app.ingestion.files import SourceFile, ingest_file
from app.retrieval.encoder import DIMENSION
from app.retrieval.evidence import Budget, Tokens, file_pages
from app.retrieval.index import Search
from app.retrieval.vectors import MAX_CACHE_BYTES
from examples.file_samples import coaching_pdf


class CountingEncoder:
    budget = Budget(lambda text: Tokens(3, ((0, len(text)),)), 256)
    document_calls = 0
    batch_size = 8
    signature = "one"

    def documents(self, texts):
        self.document_calls += 1
        self.inputs = texts
        out = np.zeros((len(texts), DIMENSION), np.float32)
        for row, text in zip(out, texts, strict=True):
            row[ord(text[0])] = 1
        return out


def pages(title="first", last="Beta"):
    data = coaching_pdf((("Alpha",), ("Alpha",), (last,)), title=title)
    return file_pages(ingest_file(SourceFile(filename="exercise.pdf", source_id="key", data=data)))


def test_cache_reattaches_current_metadata_and_reuses_exact_text(tmp_path):
    cache = tmp_path / "vectors"
    encoder = CountingEncoder()
    cold = Search.build(pages(), encoder, cache=cache)
    assert set(encoder.inputs) == {"Alpha", "Beta"}
    assert cold.stats.recomputed_vectors == 2 and cold.stats.occurrences == 3
    assert b"Alpha" not in cache.read_bytes() and b"exercise" not in cache.read_bytes()
    warm = Search.build(pages("changed")[::-1], encoder, cache=cache)
    assert warm.stats.reused_rows == 3 and warm.stats.document_calls == 0
    assert np.array_equal(warm.index.rows, cold.index.rows[::-1])
    assert len({r.occurrence_id for r in warm.index.records}) == 3
    old = cold.index.records[0]
    new = warm.index.records[-1]
    assert old.passage_id == new.passage_id and old.occurrence_id != new.occurrence_id
    assert new.source.file_revision != old.source.file_revision
    edited = Search.build(pages("changed", "Gamma"), encoder, cache=cache)
    assert edited.stats.reused_rows == 2 and edited.stats.recomputed_vectors == 1
    encoder.signature = "two"
    changed = Search.build(edited.pages, encoder, cache=cache)
    assert changed.stats.recomputed_vectors == 2 and changed.stats.reused_rows == 0


@pytest.mark.parametrize(
    "fault", ["truncated", "large", "duplicate", "shape", "dtype", "norm", "nan", "digest"]
)
def test_rebuild_damaged_bytes(tmp_path, fault):
    path = tmp_path / "vectors"
    encoder = CountingEncoder()
    expected = Search.build(pages(), encoder, cache=path)
    blob = path.read_bytes()
    header, body = blob[32:].split(b"\n", 1)
    meta = json.loads(header)
    if fault == "duplicate":
        meta["keys"][0] = meta["keys"][1]
    elif fault == "shape":
        meta["shape"] = [2, 256]
    elif fault == "dtype":
        meta["dtype"] = "<f8"
    elif fault == "norm":
        body = bytes(len(body))
    elif fault == "nan":
        body = np.array([np.nan], dtype="<f4").tobytes() + body[4:]
    payload = json.dumps(meta).encode() + b"\n" + body
    raw = hashlib.sha256(payload).digest() + payload
    if fault == "truncated":
        raw = blob[:-1]
    elif fault == "digest":
        raw = blob[:32] + payload
    elif fault == "large":
        raw = bytes(MAX_CACHE_BYTES + 1)
    path.write_bytes(raw)
    restored = Search.build(pages(), encoder, cache=path)
    assert restored.stats.recomputed_vectors == 2 and path.read_bytes() == blob
    assert np.array_equal(expected.index.rows, restored.index.rows)


def test_interrupted_publication_preserves_old_file(tmp_path, monkeypatch):
    path = tmp_path / "vectors"
    encoder = CountingEncoder()
    Search.build(pages(), encoder, cache=path)
    before = path.read_bytes()

    def interrupt(*args):
        raise OSError("interrupted")

    monkeypatch.setattr(Path, "replace", interrupt)
    with pytest.raises(OSError, match="interrupted"):
        Search.build(pages(last="Gamma"), encoder, cache=path)
    assert path.read_bytes() == before and list(tmp_path.iterdir()) == [path]
