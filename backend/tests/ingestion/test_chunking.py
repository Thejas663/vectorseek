import random

import pytest

from app.ingestion import IngestionError, ProcessingConfig, SourceDocument, ingest
from app.ingestion.documents import MAX_CHUNK_CHARS, MAX_PASSAGES, MAX_TEXT_CHARS
from app.ingestion.normalization import normalize


def split(text: str, size: int, overlap: int = 0):
    return ingest(
        SourceDocument(title="Test", text=text, source_id="fixture"),
        ProcessingConfig(max_chunk_chars=size, overlap_chars=overlap),
    )


def test_boundaries_and_balancing() -> None:
    assert [p.text for p in split("x" * 9, 10).passages] == ["x" * 9]
    assert [p.text for p in split("x" * 10, 10).passages] == ["x" * 10]
    beyond = split("x" * 11, 10)
    assert [p.char_count for p in beyond.passages] == [6, 5]
    assert beyond.warnings[0].code == "hard_split"
    assert [p.text for p in split("abcd ef", 3).passages] == ["abc", "d", "ef"]


def test_paragraph_sentence_and_word_preferences() -> None:
    assert split("A short paragraph.\n\nHere is the next one.", 28, 5).passages[0].text == (
        "A short paragraph."
    )
    assert split("Wait for it. Then hit the ball.", 20).passages[0].text == "Wait for it."
    assert split("Hi.\n\nSecond words.", 10).passages[0].text == "Hi."
    assert split("hit a straight drive", 10).passages[0].text == "hit a"


def test_repeated_text_maps_to_the_correct_original_occurrence() -> None:
    raw = "\ufeff  🏏  ಓಟ\r\n\r\n🏏\tಓಟ\r\r🏏 ಓಟ   "
    passages = split(raw, 4).passages
    assert [p.text for p in passages] == ["🏏 ಓಟ"] * 3
    assert [(p.source_start, p.source_end) for p in passages] == [(3, 8), (12, 16), (18, 22)]
    assert [raw[p.source_start : p.source_end] for p in passages] == ["🏏  ಓಟ", "🏏\tಓಟ", "🏏 ಓಟ"]
    assert len({p.passage_id for p in passages}) == 3


def test_limits_apply_before_a_partial_result_can_escape() -> None:
    assert split("x" * MAX_PASSAGES, 1).passage_count == MAX_PASSAGES
    with pytest.raises(IngestionError) as failure:
        split("x" * (MAX_PASSAGES + 1), 1)
    assert failure.value.code == "passage_limit"
    with pytest.raises(IngestionError) as failure:
        split("x\n\n" * 100, 8, 4)
    assert failure.value.code == "expansion_limit"


def check_invariants(raw: str, size: int, overlap: int) -> None:
    result = split(raw, size, overlap)
    normalized = normalize(SourceDocument(title="Test", text=raw)).text
    assert result == split(raw, size, overlap)
    assert 1 <= result.passage_count <= MAX_PASSAGES
    assert sum(p.char_count for p in result.passages) <= 2 * len(normalized)
    previous_start, previous_end = -1, 0
    for ordinal, passage in enumerate(result.passages):
        start, end = passage.normalized_start, passage.normalized_end
        assert 0 <= start < end <= len(normalized)
        assert start > previous_start and end > previous_end
        assert previous_end - start <= overlap
        assert not normalized[previous_end:start].strip()
        assert passage.ordinal == ordinal
        assert passage.text == normalized[start:end] == passage.text.strip()
        assert 0 < passage.char_count == end - start <= size
        assert 0 <= passage.source_start < passage.source_end <= len(raw)
        original = raw[passage.source_start : passage.source_end]
        assert normalize(SourceDocument(title="Test", text=original)).text == passage.text
        previous_start, previous_end = start, end
    assert previous_end == len(normalized)


def test_long_unbroken_and_long_sentence_at_limits() -> None:
    check_invariants("a" * MAX_TEXT_CHARS, MAX_CHUNK_CHARS, MAX_CHUNK_CHARS // 2)
    check_invariants("run fast " * 300 + "now.", 64, 12)
    check_invariants("abcd " * 30, 1, 0)


def test_seeded_unicode_and_whitespace_invariants() -> None:
    rng = random.Random(20261230)
    pieces = [
        "x",
        "4.6",
        "187/5",
        "!",
        "ओवर",
        "ಓಟ",
        "🏏",
        "𝄞",
        "e\u0301",
        "  ",
        "\r",
        "\r\n",
        "\t",
        "\n\n",
    ]
    for _ in range(300):
        raw = "\ufeff" + "".join(rng.choices(pieces, k=rng.randrange(1, 90))) + "Y"
        size = rng.randrange(1, 80)
        check_invariants(raw, size, rng.randint(0, size // 2))
