"""The corpus allowlist is independent of evaluation data."""

import hashlib
import json
from pathlib import Path

from app.ingestion.files import FileLimits, SourceFile, ingest_file
from app.retrieval.evidence import Page, Record, file_pages

EXAMPLES = Path(__file__).resolve().parent
NOTES = (
    "01-death-over-batting.txt",
    "02-playing-fast-bowling.txt",
    "03-facing-yorkers.txt",
    "04-playing-spin.txt",
    "05-building-an-innings.txt",
    "06-chasing-a-target.txt",
    "07-powerplay-strategy.txt",
    "08-swing-bowling.txt",
    "09-wicketkeeping.txt",
    "10-field-placement.txt",
    "11-running-between-wickets.txt",
    "12-catching-practice.txt",
)
FIXTURE_SHA256 = "69169ca8f375ae362738c357e507c68a53dff5946d81e2707f7c3d34636727e4"


def local_file(path: Path) -> tuple[Page, ...]:
    if not path.is_file():
        raise ValueError("Supply a readable regular file.")
    with path.open("rb") as stream:
        data = stream.read(FileLimits().max_file_bytes + 1)
    return file_pages(ingest_file(SourceFile(filename=path.name, data=data)))


def cricket_pages() -> tuple[Page, ...]:
    return tuple(local_file(EXAMPLES / "cricket" / name)[0] for name in NOTES)


def questions(pages: tuple[Page, ...]) -> list[dict]:
    raw = (EXAMPLES / "cricket-dev.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != FIXTURE_SHA256:
        raise ValueError("The frozen Phase 03 development fixture has changed.")
    fixture = json.loads(raw)
    by_name = {p.source.filename: p for p in pages}
    for q in fixture["queries"]:
        t = q["target"]
        page = by_name.get(t["filename"])
        a, b = t["source_start"], t["source_end"]
        if (
            page is None
            or page.source.page_number != t["page_number"]
            or page.source.file_revision != t["file_revision"]
            or page.original[a:b] != t["quote"]
            or not any(
                p.source_start <= a < b <= p.source_end
                and p.processing_version == fixture["passage_policy"]
                and p.ordinal == t["baseline_ordinal"]
                for p in page.passages
            )
        ):
            raise ValueError(f"Stale development label {q['id']} for {t['filename']}.")
    if len(pages) != 12 or sum(len(p.passages) for p in pages) != 15:
        raise ValueError("Expected the original 12 notes and 15 parent passages.")
    return fixture["queries"]


def qualifies(record: Record, target: dict) -> bool:
    return (
        record.source.filename == target["filename"]
        and record.source.file_revision == target["file_revision"]
        and record.source.page_number == target["page_number"]
        and record.source_start
        <= target["source_start"]
        < target["source_end"]
        <= record.source_end
    )
