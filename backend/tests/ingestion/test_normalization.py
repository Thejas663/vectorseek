import pytest

from app.ingestion import SourceDocument
from app.ingestion.normalization import normalize


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "\ufeff \t  Dhoni   scored 90 runs.\r\n\r\nIndia won. \r",
            "Dhoni scored 90 runs.\n\nIndia won.",
        ),
        ("a\r\nb\rc\t\td \t\n \n\n\n e", "a\nb\nc d\n\ne"),
        ("A\u00a0B\u2028C\u2029D", "A B\nC\n\nD"),
        (
            "187/5 (19.2 ov.) — Dr. Rao: x² + y = 3.14!",
            "187/5 (19.2 ov.) — Dr. Rao: x² + y = 3.14!",
        ),
        ("ಕನ್ನಡ\tहिन्दी  🏏  𝄞 e\u0301", "ಕನ್ನಡ हिन्दी 🏏 𝄞 e\u0301"),
    ],
)
def test_conservative_and_idempotent(raw: str, expected: str) -> None:
    value = normalize(SourceDocument(title="Notes", text=raw))
    assert value.text == expected
    assert normalize(SourceDocument(title="Notes", text=value.text)).text == expected
    start, end = value.source_span(0, len(expected))
    assert raw[start:end] == raw.removeprefix("\ufeff").strip()


def test_span_mapping_rejects_untrimmed_or_invalid_bounds() -> None:
    value = normalize(SourceDocument(title="Notes", text=" A   B "))
    assert value.source_span(2, 3) == (5, 6)
    for start, end in [(-1, 2), (0, 0), (0, 4), (0, 2), (1, 3)]:
        with pytest.raises(ValueError):
            value.source_span(start, end)
