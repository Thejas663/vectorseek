"""Run the file pipeline locally. Print private source text only on explicit request."""

import argparse
import tracemalloc
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from app.ingestion import SourceDocument
from app.ingestion.files import FileError, FileLimits, FilePreview, SourceFile, ingest_file
from app.ingestion.files.extraction import extract_file
from app.ingestion.files.pipeline import process_pages
from app.ingestion.normalization import normalize

from .file_samples import NOTE, coaching_pdf


def benchmark() -> None:
    print("Median of 7 warm runs (ms), excluding generation, I/O and JSON")
    print("sample bytes chars passages extract process total peak_python_KiB")
    for name, data in [
        ("short.txt", NOTE.encode()),
        ("long.txt", ((NOTE + "\n") * 1900).encode()),
        *((f"{n}.pdf", coaching_pdf((("Running drill", *([NOTE] * 14)),) * n)) for n in (1, 5, 20)),
    ]:
        source = SourceFile(filename=name, data=data)
        ingest_file(source)
        runs = []
        for _ in range(7):
            start = perf_counter_ns()
            extracted = extract_file(source)
            middle = perf_counter_ns()
            result = process_pages(extracted)
            end = perf_counter_ns()
            runs.append((middle - start, end - middle, end - start))
        times = [f"{median(series) / 1e6:.3f}" for series in zip(*runs, strict=True)]
        tracemalloc.start()
        try:
            ingest_file(source)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        print(
            name,
            len(data),
            result.extracted_char_count,
            result.passage_count,
            *times,
            f"{peak / 1024:.1f}",
        )


def summarize(result: FilePreview, *, sample: bool) -> None:
    print(f"{result.filename} ({result.file_type}, {result.byte_size} bytes)")
    print(f"File ID {result.file_id}\nRevision {result.file_revision}")
    print(
        f"{result.page_count} pages, {result.pages_with_text} with text, "
        f"{result.passage_count} passages"
    )
    for warning in result.warnings:
        print(f"Page {warning.page_number} | {warning.code} | {warning.message}")
    for page in result.pages:
        if not page.passages:
            continue
        passage = page.passages[0]
        original = page.extracted_text[passage.source_start : passage.source_end]
        rebuilt = normalize(SourceDocument(title="Slice", text=original)).text
        if rebuilt != passage.text:
            raise RuntimeError("Source reconstruction failed")
        print(f"Page {page.page_number} | passage {passage.ordinal} | {passage.passage_id}")
        print(
            f"  Source [{passage.source_start}, {passage.source_end}) -> normalized "
            f"[{passage.normalized_start}, {passage.normalized_end}) | reconstruction verified"
        )
        if sample:
            print(f"  {rebuilt!r}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--sample", action="store_true", help="Generate a coaching PDF (default)")
    inputs.add_argument("--file", type=Path)
    inputs.add_argument("--benchmark", action="store_true")
    parser.add_argument("--json", action="store_true", help="Include full extracted text in JSON")
    args = parser.parse_args()
    if args.benchmark:
        if args.json:
            parser.error("--benchmark prints timing summaries only")
        benchmark()
        return
    try:
        if args.file:
            if not args.file.is_file():
                parser.error("Supply a readable regular file")
            with args.file.open("rb") as stream:
                source = SourceFile(
                    filename=args.file.name, data=stream.read(FileLimits().max_file_bytes + 1)
                )
        else:
            source = SourceFile(filename="Running drill.pdf", data=coaching_pdf())
        result = ingest_file(source)
    except OSError:
        parser.error("Could not read the selected file")
    except FileError as exc:
        parser.error(f"{exc.code} | {exc}")
    if args.json:
        print(result.model_dump_json(indent=2))
    else:
        summarize(result, sample=args.file is None)


if __name__ == "__main__":
    main()
