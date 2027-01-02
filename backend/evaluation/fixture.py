"""Verify the byte-frozen inputs before constructing any ranking."""

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from app.ingestion.files import SourceFile, ingest_file
from app.ingestion.pipeline import DEFAULT_CONFIG
from app.retrieval.evidence import Page, file_pages, prepare
from app.retrieval.weights import MANIFEST, tokenizer_budget
from examples.search_corpus import EXAMPLES, NOTES, qualifies, questions

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SHA = "f84dde57b7c1a56bf5320b2cbafd7127a4a36df3d188e01c0f9ddb5db24881e0"
BASE = "5648e4ddd29e413155aa655ffabd2b324104cc3c"
MODEL = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODES = ("lexical", "semantic", "hybrid")
SETTINGS = dict(
    max_chunk_chars=600,
    overlap_chars=100,
    alpha=0.5,
    index="exact",
    primary_metric="Hit@3",
    comparison=list(MODES),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Split:
    name: str
    files: dict[str, bytes]
    pages: tuple[Page, ...]
    labels: list[dict]
    depth: int

    @property
    def manifest(self):
        return {k: digest(v) for k, v in self.files.items()}

    @property
    def fingerprint(self):
        return digest("".join(f"{sha}  {name}\n" for name, sha in self.manifest.items()).encode())


def inputs():
    raw = (HERE / "holdout-v1.json").read_bytes()
    require(digest(raw) == SHA, "Frozen v1 checksum mismatch")
    data = json.loads(raw)
    require(
        data["schema"] == "vectorseek.holdout.v1"
        and data["settings"] == SETTINGS
        and data["baseline"] == BASE,
        "Changed evaluation protocol",
    )
    require(
        MANIFEST["revision"] == MODEL
        and DEFAULT_CONFIG.max_chunk_chars == 600
        and DEFAULT_CONFIG.overlap_chars == 100,
        "Unexpected production settings",
    )
    directory = EXAMPLES / "cricket"
    require(
        {p.name for p in directory.iterdir()} == set(NOTES), "Unexpected coaching source inventory"
    )
    splits = []
    for collection, (name, depth) in zip(
        data["collections"], [("cricket", 15), ("engineering", 12)], strict=True
    ):
        docs = collection["documents"]
        require(
            collection["id"] == name
            and collection["expected_occurrences"] == depth
            and len(docs) == 12,
            "Unexpected collection",
        )
        files = {}
        for i, doc in enumerate(docs):
            f = doc["filename"]
            require(
                f not in files and re.fullmatch(r"[0-9]{2}-[a-z-]+\.txt", f),
                "Unsafe or repeated filename",
            )
            if name == "cricket":
                require(f == NOTES[i] and not (directory / f).is_symlink(), "Invalid cricket input")
                content = (directory / f).read_bytes()
            else:
                content = doc["text"].encode("utf-8")
                require(content.endswith(b"\n"), "Expected final LF")
            require(content.strip() and digest(content) == doc["sha256"], f"File mismatch: {f}")
            files[f] = content
        pages = tuple(
            p
            for f, content in files.items()
            for p in file_pages(ingest_file(SourceFile(filename=f, data=content)))
        )
        require(len(pages) == 12, "Expected one page per text file")
        for p, (f, raw_file) in zip(pages, files.items(), strict=True):
            require(
                p.source.filename == f
                and p.source.file_revision == digest(raw_file)
                and p.original == raw_file.decode()
                and p.source.page_number == 1,
                "Source changed during processing",
            )
        if name == "cricket":
            splits.append(Split("development", files, pages, questions(pages), depth))
        labels = collection["queries"]
        for label in labels:
            target = label["target"]
            target["file_revision"] = digest(files[target["filename"]])
        splits.append(Split(name, files, pages, labels, depth))
    seen = set()
    for split, prefix, n in zip(splits, "QCE", (15, 24, 12), strict=True):
        require(
            [q["id"] for q in split.labels] == [f"{prefix}{i:02d}" for i in range(1, n + 1)],
            "Unexpected IDs",
        )
        for q in split.labels:
            norm = " ".join(unicodedata.normalize("NFKC", q["query"]).casefold().split())
            require(norm and norm not in seen, "Duplicate or empty question")
            seen.add(norm)
            t = q["target"]
            a, b = t["source_start"], t["source_end"]
            text = split.files[t["filename"]].decode()
            require(
                t["page_number"] == 1
                and t["file_revision"] == split.manifest[t["filename"]]
                and 0 <= a < b <= len(text)
                and t["quote"].strip()
                and text[a:b] == t["quote"],
                q["id"] + " stale target",
            )
    return splits


def preflight():
    budget = tokenizer_budget()
    require(budget.limit == 256, "Wrong tokenizer limit")
    summary = {}
    for split in inputs():
        records = prepare(split.pages, budget)
        require(
            len(records) == split.depth and all(r.child_id is None for r in records),
            "Unexpected final occurrences",
        )
        lengths = []
        coverage = {}
        for q in split.labels:
            lengths.append(budget.tokenize(budget.query(q["query"])).count)
            count = sum(qualifies(r, q["target"]) for r in records)
            require(count > 0 and (q["id"] != "C22" or count == 2), "Missing coverage: " + q["id"])
            coverage[q["id"]] = count
        summary[split.name] = dict(
            files=len(split.files),
            manifest_sha256=split.fingerprint,
            occurrences=len(records),
            questions=len(lengths),
            max_tokens=max(lengths),
            multiple={k: v for k, v in coverage.items() if v > 1},
        )
    return summary


if __name__ == "__main__":
    print(json.dumps(preflight(), indent=2))
