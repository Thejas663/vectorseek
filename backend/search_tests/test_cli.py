"""Drive the actual shell entry point. Keep test files temporary and watch the public cache."""

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from app.retrieval import weights
from app.retrieval.weights import BACKEND
from examples.file_samples import CALL, coaching_pdf

ROOT = BACKEND.parent
CLI = ROOT / "scripts" / "demo-search.sh"


def invoke(*args):
    return subprocess.run(
        [CLI, *args], cwd=ROOT, capture_output=True, text=True, timeout=90, check=False
    )


def report(*args):
    process = invoke(*args, "--json")
    assert process.returncode == 0, process.stderr
    return json.loads(process.stdout)


def cache_state():
    path = BACKEND / "embeddings" / "cricket.vectors"
    if path.exists():
        return path.stat().st_mtime_ns, path.read_bytes()
    return None


def test_tokenizer_only_checksums_are_required(tmp_path, monkeypatch):
    monkeypatch.setattr(weights, "DIRECTORY", tmp_path)
    (tmp_path / "tokenizer.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match=r"invalid tokenizer\.json"):
        weights.tokenizer_budget()


def test_legacy_report_and_hybrid_endpoint_agree():
    legacy = report("--top-k", "99")
    hybrid = report("--mode", "hybrid", "--alpha", "1", "--top-k", "99", "--explain")
    assert legacy["mode"] == "cricket notes" and "alpha" not in legacy
    assert len(legacy["hits"]) == len(hybrid["hits"]) == 15
    for old, hit in zip(legacy["hits"], hybrid["hits"], strict=True):
        assert old == {"record": hit["record"], "score": hit["cosine"]}
        assert old["score"] == hit["score"]


def test_lexical_without_encoder_or_cache():
    before = cache_state()
    result = report("--mode", "lexical", "--query", "gloves before reaching", "--top-k", "1")
    assert result["query_calls"] == result["document_calls"] == 0
    (hit,) = result["hits"]
    assert hit["record"]["source"]["filename"] == "09-wicketkeeping.txt"
    assert [m["term"] for m in hit["matches"]] == ["before", "gloves", "reaching"]
    assert hit["score"] == math.fsum(m["contribution"] for m in hit["matches"])
    # Also run main in a fresh interpreter with imports and cache access guarded.
    script = """
import sys
def guard(event, args):
    if event == 'open' and 'cricket.vectors' in str(args[0]):
        raise AssertionError("embedding cache accessed")
sys.addaudithook(guard)
from examples.demo_search import main
main()
for name in ('torch', 'transformers', 'sentence_transformers', 'faiss', 'app.retrieval.encoder'):
    assert name not in sys.modules, name
"""
    process = subprocess.run(
        [sys.executable, "-P", "-c", script, "--mode", "lexical", "--query", "?!", "--json"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    empty = json.loads(process.stdout)
    assert empty["hits"] == [] and "No lexical terms" in empty["lexical"]["reason"]
    assert cache_state() == before


def test_compared_file_and_explanations(tmp_path: Path):
    path = tmp_path / "Running drill.pdf"
    path.write_bytes(coaching_pdf())
    before = cache_state()
    result = report(
        "--file",
        str(path),
        "--query",
        "turning",
        "--compare",
        "--alpha",
        "0.25",
        "--top-k",
        "99",
        "--explain",
    )
    assert cache_state() == before and list(tmp_path.iterdir()) == [path]
    assert result["warnings"] == [{"page": 2, "code": "NO_EXTRACTABLE_TEXT_ON_PAGE"}]
    assert result["query_calls"] == result["document_calls"] == 1
    assert result["build"]["occurrences"] == 2 and result["build"]["reused_rows"] == 0
    ranks = result["rankings"]
    assert len(ranks["lexical"]) == 1 and len(ranks["hybrid"]) == len(ranks["semantic"]) == 2
    assert len({h["record"]["occurrence_id"] for h in ranks["hybrid"]}) == 2
    assert {h["record"]["source"]["page_number"] for h in ranks["hybrid"]} == {1, 3}
    lex_max = ranks["lexical"][0]["score"]
    hi, lo = [h["score"] for h in ranks["semantic"]]
    assert result["normalization"]["cosine"] == {"min": lo, "max": hi, "constant": False}
    for rank, hit in enumerate(ranks["hybrid"], 1):
        assert hit["hybrid_rank"] == rank
        assert hit["record"] == ranks["semantic"][hit["semantic_rank"] - 1]["record"]
        assert CALL in hit["record"]["excerpt"]
        assert hit["record"]["source"]["filename"] == path.name
        assert hit["lexical_rank"] == (1 if hit["matches"] else None)
        bm25 = sum(m["contribution"] for m in hit["matches"])
        left = 0.75 * bm25 / lex_max
        right = 0.25 * (hit["cosine"] - lo) / (hi - lo)
        assert abs(hit["lexical_weighted"] - left) < 1e-12
        assert abs(hit["semantic_weighted"] - right) < 1e-12
        assert abs(hit["score"] - left - right) < 1e-12
        assert hit["score"] == hit["sum"]


@pytest.mark.parametrize(
    "args",
    [
        ("--compare", "--mode", "semantic"),
        ("--setup", "--compare"),
        ("--evaluate", "--compare", "--alpha", "0.9"),
        ("--benchmark", "--explain"),
        ("--evaluate", "--mode", "lexical"),
        ("--file", "missing.pdf"),
        ("--top-k", "0"),
        ("--top-k", "true"),
        ("--alpha", "0.5"),
        ("--mode", "lexical", "--alpha", "0"),
        ("--mode", "hybrid", "--alpha", "nan"),
        ("--compare", "--alpha", "inf"),
        ("--compare", "--alpha", "1.01"),
        ("--mode", "lexical", "--query", "x " * 255),
    ],
)
def test_invalid_options(args):
    process = invoke(*args, "--json")
    assert process.returncode == 2 and not process.stdout
    assert "error:" in process.stderr and "Traceback" not in process.stderr
