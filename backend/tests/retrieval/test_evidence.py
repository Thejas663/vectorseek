"""No model, native vector library or downloads needed for these invariants."""

import re
from dataclasses import replace

import pytest

from app.ingestion import ProcessingConfig, SourceDocument
from app.ingestion.files import SourceFile, ingest_file
from app.ingestion.normalization import normalize
from app.retrieval.evidence import Budget, Tokens, document_page, file_pages, prepare
from examples.file_samples import CALL, coaching_pdf
from examples.search_corpus import cricket_pages, qualifies, questions


def words(value: str) -> Tokens:
    offsets = tuple(match.span() for match in re.finditer(r"\S+", value))
    return Tokens(len(offsets) + 2, offsets)


def test_fixture_is_complete_and_ordinals_do_not_decide_hits() -> None:
    pages = cricket_pages()
    labels = questions(pages)
    assert [q["id"] for q in labels] == [f"Q{i:02d}" for i in range(1, 16)]
    records = prepare(pages, Budget(words, 256))
    assert len(records) == 15
    for q in labels:
        t = q["target"]
        (result,) = [r for r in records if qualifies(r, t)]
        assert qualifies(replace(result, ordinal=999), t)
        assert not qualifies(replace(result, source_start=t["source_start"] + 1), t)
        assert not qualifies(replace(result, source_end=t["source_end"] - 1), t)
        for field, value in (
            ("page_number", 2),
            ("filename", "elsewhere"),
            ("file_revision", "0" * 64),
        ):
            assert not qualifies(
                replace(result, source=replace(result.source, **{field: value})), t
            )


def test_stale_source_stops_evaluation() -> None:
    pages = cricket_pages()
    edited = replace(pages[0], source=replace(pages[0].source, file_revision="0" * 64))
    with pytest.raises(ValueError, match="Stale development label Q01"):
        questions((edited, *pages[1:]))


def test_ordinary_text_fits_exactly_and_keeps_identity() -> None:
    doc = SourceDocument(title="Catching", text="  Step   across.\r\nWatch. ", source_id="A")
    page = document_page(doc)
    (r,) = prepare((page,), Budget(words, 5))
    (parent,) = page.passages
    assert r.child_id is None and r.passage_id == parent.passage_id
    assert r.text == parent.text and r.token_count == 5
    assert r.excerpt == "Step   across.\r\nWatch."
    assert r.source.file_id is None and r.source.page_id == parent.document_id
    assert r.source.page_number is None
    assert r.source.page_text_revision == doc.revision


def test_repeated_unicode_and_suffix_survive_subdivision() -> None:
    text = "\ufeff " + ("ನಮಸ್ಕಾರ  खेलो 🏏\tCafe\u0301\r\n" * 30) + "distinctive finish"
    doc = SourceDocument(title="R", text=text, page_number=8)
    page = document_page(doc, ProcessingConfig(max_chunk_chars=4096, overlap_chars=0))
    (parent,) = page.passages
    budget = Budget(words, 10)
    rows = prepare((page,), budget)
    assert rows == prepare((page,), budget)
    assert len({r.child_id for r in rows}) == len(rows) > 1
    assert len({r.occurrence_id for r in rows}) == len(rows)
    assert rows[-1].text.endswith("distinctive finish")
    covered = set()
    previous_end = 0
    for r in rows:
        assert r.source.page_number == 8 and r.passage_id == parent.passage_id
        assert r.token_count == words(r.text).count <= 10
        assert r.normalized_end > previous_end
        assert words(parent.text[r.normalized_start : previous_end]).count <= 4
        previous_end = r.normalized_end
        raw = text[r.source_start : r.source_end]
        assert normalize(SourceDocument(title="S", text=raw)).text == r.text
        assert r.text == parent.text[r.normalized_start : r.normalized_end]
        covered.update(range(r.normalized_start, r.normalized_end))
    assert all(c.isspace() or i in covered for i, c in enumerate(parent.text))


def test_complete_quote_must_fit_in_a_single_child() -> None:
    pages = cricket_pages()
    target = questions(pages)[3]["target"]
    records = prepare(pages, Budget(words, 6))
    assert not any(qualifies(r, target) for r in records)


def test_repeated_pages_keep_empty_physical_page_and_independent_ids() -> None:
    data = coaching_pdf(((CALL,), None, (CALL,)))
    pages = file_pages(ingest_file(SourceFile(filename="repeated.pdf", data=data)))
    assert pages[1].warnings == ("NO_EXTRACTABLE_TEXT_ON_PAGE",)
    first, last = prepare(pages, Budget(words, 256))
    assert (first.source.page_number, last.source.page_number) == (1, 3)
    assert first.text == last.text == CALL
    assert first.occurrence_id != last.occurrence_id
    assert first.source.file_revision == last.source.file_revision


def test_wrong_source_and_duplicate_identity_fail_closed() -> None:
    page = document_page(SourceDocument(title="t", text="one two three"))
    with pytest.raises(ValueError, match="revision"):
        prepare([replace(page, original="one two")], Budget(words, 10))
    with pytest.raises(ValueError, match="Duplicate occurrence"):
        prepare([page, page], Budget(words, 10))


def test_query_guard_before_tokenization_and_after_special_tokens() -> None:
    def forbidden(value):
        raise AssertionError("tokenizer called")

    for text in ("", " \r\n", "\ufeff  ", "a" * 4097):
        with pytest.raises(ValueError):
            Budget(forbidden, 5).query(text)
    budget = Budget(words, 5)
    assert budget.query("  a b c ") == "a b c"
    with pytest.raises(ValueError, match="6 tokens"):
        budget.query("a b c d")
    with pytest.raises(ValueError, match="no room"):
        list(Budget(words, 2).windows("word"))


def test_mixed_file_revision_rejected() -> None:
    (page,) = file_pages(ingest_file(SourceFile(filename="runs.txt", data=b"Call early.")))
    stale = replace(page, source=replace(page.source, file_revision="0" * 64))
    with pytest.raises(ValueError, match="file revision"):
        prepare((stale,), Budget(words, 256))
