"""Reproducible local examples using only the Python ingestion interface."""

import argparse
import json
import statistics
import timeit
import tracemalloc
from pathlib import Path

from app.ingestion import ProcessingConfig, SourceDocument, ingest, ingest_collection
from app.ingestion.normalization import normalize


def cricket_demo(repeat_first: bool) -> dict:
    documents = []
    for path in sorted(Path(__file__).with_name("cricket").glob("*.txt")):
        slug = path.stem.split("-", 1)[1]
        documents.append(
            SourceDocument(
                source_id=f"cricket-{slug}",
                source_ref=f"cricket/{path.name}",
                title=slug.replace("-", " ").title(),
                text=path.read_bytes().decode("utf-8"),
            )
        )
    if repeat_first:
        documents.append(documents[0])
    config = ProcessingConfig()
    entries = ingest_collection(documents, config)
    results = [item.result for item in entries if item.result is not None]
    first = results[0].passages[0]
    original = documents[0].text[first.source_start : first.source_end]
    restored = normalize(SourceDocument(title="Excerpt", text=original)).text
    if restored != first.text:
        raise RuntimeError("Source reconstruction failed")
    return {
        "submitted": len(entries),
        "processed": len(results),
        "passages": sum(r.passage_count for r in results),
        "original_chars": sum(r.original_char_count for r in results),
        "normalized_chars": sum(r.normalized_char_count for r in results),
        "duplicates": [
            {"index": i, "duplicate_of": entry.duplicate_of}
            for i, entry in enumerate(entries)
            if entry.status == "duplicate"
        ],
        "config": config.model_dump(),
        "sample": first.model_dump(),
        "original_slice": original,
        "reconstruction_matches": restored == first.text,
    }


def benchmark() -> None:
    """Time validation and ingestion together. Measure Python allocations separately."""
    unit = "Call early.  Run the first run hard.\r\n\r\nWatch the throw and turn.\n"
    print("input_chars,passages,median_ms,peak_python_kib")
    for length in (10_000, 50_000, 100_000):
        text = (unit * (length // len(unit) + 1))[:length]

        def run(text: str = text):
            return ingest(SourceDocument(source_id="warmup", title="Drill", text=text))

        for _ in range(3):
            run()
        seconds = timeit.repeat(run, repeat=11, number=1)
        tracemalloc.start()
        try:
            count = run().passage_count
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        print(f"{length},{count},{statistics.median(seconds) * 1000:.3f},{peak / 1024:.1f}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat-first", action="store_true", help="Append a duplicate submission")
    parser.add_argument("--json", action="store_true", help="Print the demonstration as JSON")
    parser.add_argument("--benchmark", action="store_true", help="Measure generated text instead")
    args = parser.parse_args()
    if args.benchmark:
        if args.repeat_first or args.json:
            parser.error("--benchmark is a standalone CSV report")
        benchmark()
        return

    report = cricket_demo(args.repeat_first)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    print(f"Documents processed: {report['processed']} of {report['submitted']} submitted")
    print(f"Passages: {report['passages']} | Duplicates: {len(report['duplicates'])}")
    for item in report["duplicates"]:
        print(f"Submission {item['index']} repeats submission {item['duplicate_of']} (zero-based)")
    print(
        f"Characters: {report['original_chars']} original, {report['normalized_chars']} normalized"
    )
    print(f"Processing: {report['config']['version']} (maximum and overlap in characters)")
    sample = report["sample"]
    print(f"Document: {sample['document_id']}\nPassage: {sample['passage_id']}")
    print(f"Source [{sample['source_start']}, {sample['source_end']})")
    print(f"Original slice: {report['original_slice']!r}")
    print(f"\n{sample['text']}\n")
    print(f"Normalized source matches passage: {report['reconstruction_matches']}")


if __name__ == "__main__":
    main()
