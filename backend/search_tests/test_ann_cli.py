"""Offline CLI and whole benchmark smoke checks. Timing and recall are measurements."""

import json
import subprocess
from pathlib import Path

import pytest

from app.retrieval.weights import BACKEND
from examples.file_samples import CALL, coaching_pdf
from examples.search_corpus import local_file

ROOT = BACKEND.parent


def invoke(command, *args):
    return subprocess.run(
        [ROOT / "scripts" / command, *args, "--json"],
        cwd=ROOT,
        timeout=120,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    "options",
    [
        ("--mode", "hybrid"),
        ("--mode", "lexical"),
        ("--compare",),
        ("--alpha", "0"),
        ("--evaluate",),
        ("--benchmark",),
        ("--setup",),
        ("--m", "1"),
        ("--ef-construction", "0"),
        ("--ef-search", "8193"),
        ("--top-k", "0"),
    ],
)
def test_graph_options_fail_cleanly(options):
    proc = invoke("demo-search.sh", "--index", "hnsw", *options)
    assert proc.returncode == 2 and proc.stdout == "" and "error:" in proc.stderr
    assert "Traceback" not in proc.stderr


def test_graph_tuning_requires_graph():
    result = invoke("demo-search.sh", "--ef-search", "32")
    assert result.returncode == 2 and "require --index hnsw" in result.stderr


def _cache():
    path = BACKEND / "embeddings" / "cricket.vectors"
    return (path.stat().st_mtime_ns, path.read_bytes()) if path.exists() else None


def test_private_pdf_graph_query(tmp_path: Path):
    path = tmp_path / "Running drill.pdf"
    path.write_bytes(coaching_pdf())
    pages = local_file(path)
    before = _cache()
    result = invoke(
        "demo-search.sh",
        "--file",
        path,
        "--query",
        CALL,
        "--index",
        "hnsw",
        "--top-k",
        "99",
        "--ef-search",
        "1",
        "--m",
        "8",
        "--ef-construction",
        "64",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["index"] == "hnsw" and data["query_calls"] == 1
    assert data["requested"] == 99 and data["effective_k"] == 2
    assert data["returned"] == len(data["hits"]) <= 2
    assert data["graph"]["effective_ef_search"] == 2 and data["graph"]["ef_search"] == 1
    assert data["graph"]["m"] == 8 and data["graph"]["ef_construction"] == 64
    assert data["warnings"][0] == {"page": 2, "code": "NO_EXTRACTABLE_TEXT_ON_PAGE"}
    assert len({hit["record"]["occurrence_id"] for hit in data["hits"]}) == data["returned"]
    assert data["returned"] > 0
    for hit in data["hits"]:
        record = hit["record"]
        src = record["source"]
        assert src["filename"] == path.name and src["page_number"] in (1, 3)
        page = pages[src["page_number"] - 1]
        assert page.source.file_revision == src["file_revision"]
        assert record["excerpt"] == page.original[record["source_start"] : record["source_end"]]
    assert before == _cache() and list(tmp_path.iterdir()) == [path]


def test_real_smoke_profile():
    before = _cache()
    result = invoke("benchmark-ann.sh", "--profile", "smoke")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    dev = report["development"]
    assert dev["queries"] == dev["records"] == dev["covered"] == 15
    assert dev["exact_scores"] == 225 and dev["exact_max_error"] < 1e-5
    assert dev["modes"]["exact"]["hit_at_3"] == 10
    assert "mrr_at_3" in dev["modes"]["hnsw"] and "mrr" not in dev["modes"]["hnsw"]
    assert report["system"]["threads"] == 1
    assert report["query_calls"] == 31 and report["document_calls"] == 34
    (size,) = report["synthetic"]["sizes"]
    assert size["occurrences"] == 256 and size["text_duplicates"] == 0
    assert set(size["native"]) == {"flat", "B64"}
    for name, measurement in size["native"].items():
        metrics = size["quality"][name]
        assert metrics["max_abs_error"] <= 1e-5 and metrics["excluded_empty"] == 0
        assert 0 <= metrics["prefixes"]["10"]["strict"]["mean"] <= 1
        assert measurement["lookup"]["samples"] == 80
        assert measurement["verified_including_warmup"]["max_abs_error"] <= 1e-5
    assert before == _cache()
