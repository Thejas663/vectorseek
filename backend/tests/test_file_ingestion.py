"""Independent byte-to-passage checks, including the original generated drill."""

import json
import subprocess
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pypdf
import pytest
import reportlab
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from app.ingestion import ProcessingConfig, SourceDocument, ingest
from app.ingestion.files import FileError, FileLimits, FilePreview, SourceFile, ingest_file
from app.ingestion.normalization import normalize
from examples.file_samples import CALL, DRILL, MARKDOWN, NOTE, coaching_pdf


def assert_attribution(result: FilePreview) -> None:
    for number, page in enumerate(result.pages, 1):
        assert (page.file_id, page.file_revision) == (result.file_id, result.file_revision)
        assert page.page_number == number
        original = page.extracted_text
        assert page.page_text_revision == sha256(original.encode()).hexdigest()
        if page.status == "no_text":
            assert not page.passages and not original.strip()
            continue
        doc = SourceDocument(
            title=result.title, source_id=result.file_id, page_number=number, text=original
        )
        normalized = normalize(doc).text
        baseline = ingest(doc, result.config)
        assert len(normalized) == page.normalized_char_count
        for p, expected in zip(page.passages, baseline.passages, strict=True):
            assert p.file_id == result.file_id and p.file_revision == result.file_revision
            assert p.page_number == number and p.document_id == page.page_id
            assert p.passage_id == expected.passage_id and p.revision == page.page_text_revision
            assert p.text == normalized[p.normalized_start : p.normalized_end]
            raw = original[p.source_start : p.source_end]
            assert normalize(SourceDocument(title="slice", text=raw)).text == p.text


def test_bom_whitespace_and_repeated_multilingual_source() -> None:
    paragraph = "ಕನ್ನಡ   खेलो 🏏\tCafe\u0301\r\nWatch  the gap."
    text = "\ufeff  " + "\r\n\r\n".join([paragraph] * 4) + " \n"
    result = ingest_file(
        SourceFile(filename="ಮೈದಾನ.TXT", data=text.encode()),
        ProcessingConfig(max_chunk_chars=35, overlap_chars=0),
    )
    (page,) = result.pages
    assert page.extracted_text == text
    assert page.passages[0].source_start == 3
    assert len({p.source_start for p in page.passages}) == result.passage_count >= 4
    assert_attribution(result)


def test_markdown_remains_source() -> None:
    text = MARKDOWN + "<script>bad()</script>\n![source](https://example.invalid/test)"
    for ext in ("MD", "markdown"):
        result = ingest_file(
            SourceFile(
                filename=f"notes.{ext}",
                data=text.encode(),
                media_type="text/markdown; charset=UTF-8",
            )
        )
        assert result.file_type == "markdown" and result.pages[0].extracted_text == text
        assert_attribution(result)


def test_embedded_font_multilingual_pdf() -> None:
    font = Path(reportlab.__file__).parent / "fonts/Vera.ttf"
    pdfmetrics.registerFont(TTFont("Vera", str(font)))
    line = "Français • Über • Türkçe • niño"
    buffer = BytesIO()
    canvas = Canvas(buffer, invariant=1)
    canvas.setFont("Vera", 14)
    canvas.drawString(50, 500, line)
    canvas.save()
    result = ingest_file(SourceFile(filename="training.PdF", data=buffer.getvalue()))
    assert result.pages[0].extracted_text == line
    assert_attribution(result)


def test_repeated_pdf_pages_are_distinct_and_blank_page_keeps_its_position() -> None:
    content = (NOTE, CALL, NOTE, CALL)
    result = ingest_file(
        SourceFile(filename="repeat.pdf", data=coaching_pdf((content, (), content))),
        ProcessingConfig(max_chunk_chars=50, overlap_chars=8),
    )
    first, blank, last = result.pages
    assert first.page_id != last.page_id and first.page_text_revision == last.page_text_revision
    assert blank.status == "no_text" and result.warnings[0].page_number == 2
    assert first.extracted_text == last.extracted_text == "\n".join(content)
    assert (
        len({p.passage_id for page in result.pages for p in page.passages}) == result.passage_count
    )
    assert_attribution(result)


def test_revision_and_identity_policy() -> None:
    data = coaching_pdf()
    source = SourceFile(filename="first.pdf", data=data)
    anonymous = ingest_file(source)
    renamed = ingest_file(source.model_copy(update={"filename": "second.pdf"}))
    assert anonymous.file_revision == sha256(data).hexdigest()
    assert anonymous.pages == renamed.pages
    assert ingest_file(source) == anonymous

    def by_id(content: bytes, key: str = "session") -> FilePreview:
        return ingest_file(SourceFile(filename="first.pdf", data=content, source_id=key))

    a = by_id(data)
    other = by_id(data, "another")
    assert a.file_id != other.file_id
    assert a.pages[0].passages[0].passage_id != other.pages[0].passages[0].passage_id
    updated = by_id(coaching_pdf((DRILL[0], None, (NOTE,))))
    metadata = by_id(coaching_pdf(title="Revised cover metadata"))
    assert len({a.file_revision, updated.file_revision, metadata.file_revision}) == 3
    assert a.file_id == updated.file_id == metadata.file_id
    assert [p.page_id for p in a.pages] == [p.page_id for p in updated.pages]
    assert a.pages[0].passages[0].passage_id == updated.pages[0].passages[0].passage_id
    assert a.pages[2].passages[0].passage_id != updated.pages[2].passages[0].passage_id
    assert a.pages[2].passages[0].passage_id == metadata.pages[2].passages[0].passage_id
    assert_attribution(updated)


@pytest.mark.parametrize(
    ("filename", "data", "code"),
    [
        ("bad.txt", b"\xffsecret", "INVALID_TEXT_ENCODING"),
        ("bad.md", b"\xef\xbb\xbf \r\n", "NO_EXTRACTABLE_TEXT"),
        ("bad.txt", b"secret\x00", "INVALID_TEXT"),
        ("bad.txt", b"secret\xef\xbb\xbf", "INVALID_TEXT"),
        ("bad.pdf", b"", "EMPTY_FILE"),
        ("bad.pdf", b"%PDF-1.3\nsecret\n%%EOF", "INVALID_PDF"),
        ("bad.pdf", coaching_pdf()[:-12], "INVALID_PDF"),
        ("bad.pdf", coaching_pdf().replace(b"/Count 3", b"/Count 2"), "INVALID_PDF"),
        ("bad.pdf", coaching_pdf((None, (), None)), "NO_EXTRACTABLE_TEXT"),
        ("bad.txt", coaching_pdf(), "UNSUPPORTED_FILE_TYPE"),
        ("bad.txt", b"PK\x03\x04secret", "UNSUPPORTED_FILE_TYPE"),
    ],
)
def test_bad_content(filename: str, data: bytes, code: str) -> None:
    with pytest.raises(FileError) as caught:
        ingest_file(SourceFile(filename=filename, data=data))
    assert caught.value.code == code and "secret" not in str(caught.value)


@pytest.mark.parametrize(
    "filename",
    ["", ".txt", " ../a.txt", r"C:\x.txt", "a%2Fb.txt", "x\x00.txt", "a\n.txt", "x" * 197 + ".txt"],
)
def test_reject_unsafe_names(filename: str) -> None:
    with pytest.raises(FileError) as caught:
        ingest_file(SourceFile(filename=filename, data=b"x"))
    assert caught.value.code == "INVALID_FILENAME"


@pytest.mark.parametrize("password", ["", "password"])
def test_encryption_rejected_even_if_no_password_needed(password: str) -> None:
    writer = pypdf.PdfWriter(clone_from=BytesIO(coaching_pdf()))
    writer.encrypt(password, owner_password="test-owner")
    output = BytesIO()
    writer.write(output)
    with pytest.raises(FileError) as caught:
        ingest_file(SourceFile(filename="locked.pdf", data=output.getvalue()))
    assert caught.value.code == "ENCRYPTED_PDF"


@pytest.mark.parametrize(
    ("limits", "code"),
    [
        (FileLimits(max_file_bytes=20), "FILE_TOO_LARGE"),
        (FileLimits(max_pages=2), "PAGE_LIMIT_EXCEEDED"),
        (FileLimits(max_page_chars=110), "EXTRACTED_TEXT_LIMIT_EXCEEDED"),
        (FileLimits(max_total_chars=226), "EXTRACTED_TEXT_LIMIT_EXCEEDED"),
        (FileLimits(max_passages=1), "PASSAGE_LIMIT_EXCEEDED"),
    ],
)
def test_per_page_and_aggregate_limits(limits: FileLimits, code: str) -> None:
    with pytest.raises(FileError) as caught:
        ingest_file(SourceFile(filename="drill.pdf", data=coaching_pdf()), limits=limits)
    assert caught.value.code == code


def test_cli_paths_privacy_and_cross_process_determinism(tmp_path: Path) -> None:
    script = Path(__file__).resolve().parents[2] / "scripts/demo-file-ingestion.sh"
    path = tmp_path / "Private drill.pdf"
    path.write_bytes(coaching_pdf())

    def run(*args: str) -> str:
        return subprocess.check_output(
            [script, "--file", path.name, *args], cwd=tmp_path, text=True
        )

    summary = run()
    assert CALL not in summary and "reconstruction verified" in summary
    first = run("--json")
    assert first == run("--json")
    assert CALL in json.loads(first)["pages"][2]["passages"][0]["text"]


def test_unreadable_embedded_form_must_not_look_complete(caplog: pytest.LogCaptureFixture) -> None:
    buffer = BytesIO()
    canvas = Canvas(buffer, invariant=1)
    canvas.drawString(50, 500, "A readable fragment")
    canvas.addLiteral("/SecretMissingForm Do")
    canvas.save()
    with pytest.raises(FileError) as caught:
        ingest_file(SourceFile(filename="bad.pdf", data=buffer.getvalue()))
    assert caught.value.code == "INVALID_PDF"
    assert "SecretMissingForm" not in caplog.text
    assert ingest_file(SourceFile(filename="ok.pdf", data=coaching_pdf())).page_count == 3


def test_text_mime_and_byte_boundaries() -> None:
    data = NOTE.encode()
    for media in (None, "text/plain; charset=utf-8", "application/octet-stream"):
        source = SourceFile(filename="note.TXT", data=data, media_type=media)
        assert ingest_file(source, limits=FileLimits(max_file_bytes=len(data))).byte_size == len(
            data
        )
    with pytest.raises(FileError) as caught:
        ingest_file(
            SourceFile(filename="note.txt", data=data, media_type="text/plain; charset=latin1")
        )
    assert caught.value.code == "UNSUPPORTED_FILE_TYPE"
