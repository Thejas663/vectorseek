"""Run a disposable demonstration with real launcher restarts. Never seed user data."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from .file_samples import CALL, coaching_pdf
from .workspace_http import FIRST, V1, elapsed, server

NOTE = {"title": "Training", "text": "🏏 velvetcrease — call early.\r\nRun two."}
EDIT = {**NOTE, "text": NOTE["text"].replace("velvetcrease", "ambercrease")}
PDF = {"file": ("running.pdf", coaching_pdf(), "application/pdf")}


def preview(api):
    assert api.client.get("/").json()["health"] == V1 + "health"
    assert "Swagger UI" in api.client.get("/docs").text
    spec = api.client.get("/openapi.json").json()
    assert V1 + "search" in spec["paths"]
    assert api.status()["documents"] == 0
    api.call("POST", "ingestion/preview", json=NOTE)
    assert api.call("POST", "ingestion/preview-file", files=PDF)["page_count"] == 3
    status = api.status()
    assert status["collection_revision"] == status["runtime"]["snapshot_builds"] == 0
    assert api.search(CALL, mode="compare")["returned"] == dict(semantic=0, lexical=0, hybrid=0)
    assert api.call("GET", "history")["total"] == 0
    for origin, expected in (("http://127.0.0.1:3000", 200), ("https://invalid.example", 400)):
        for method in ("POST", "PUT", "DELETE"):
            r = api.client.options(
                V1 + "documents/file",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": method,
                    "Access-Control-Request-Headers": "If-Match,Content-Type",
                },
            )
            assert r.status_code == expected
            assert ("access-control-allow-origin" in r.headers) == (expected == 200)
    api.call(
        "POST",
        "documents/file",
        403,
        "ORIGIN_DENIED",
        headers={"Origin": "https://invalid.example"},
        files=PDF,
    )


def cite(api, note, pdf):
    detail = api.call("GET", f"documents/{pdf}")
    assert [p["occurrences"] for p in detail["pages"]] == [1, 0, 1]
    assert detail["warnings"][0]["page_number"] == 2
    assert not api.call("GET", f"documents/{pdf}/pages/2?version=1")["text"].strip()
    results = api.search(CALL, mode="compare", top_k=20, explain=True)
    graph = api.search(CALL, index="hnsw", top_k=20)
    assert results["collection_revision"] == graph["collection_revision"] == 2
    groups = {**results["rankings"], "hnsw": graph["rankings"]["semantic"]}
    for hits in groups.values():
        for hit in hits:
            api.citation(hit)
        assert {h["evidence"]["document_id"] for h in hits} == {note, pdf}
        matching = [h["evidence"] for h in hits if h["evidence"]["document_id"] == pdf]
        assert {e["page_number"] for e in matching if CALL in e["excerpt"]} == {1, 3}
        assert len({e["occurrence_id"] for e in matching}) == 2
    return groups


def after_delete(api, note, pdf):
    assert api.call("GET", "documents")["total"] == 1
    for options in (
        {"mode": "lexical"},
        {},
        {"mode": "hybrid"},
        {"index": "hnsw"},
        {"mode": "compare"},
    ):
        result = api.search("call", top_k=20, **options)
        assert result["collection_revision"] == 4
        for hits in result["rankings"].values():
            assert [h["evidence"]["document_id"] for h in hits] == [note]
            assert hits[0]["evidence"]["version"] == 2
            api.citation(hits[0])
    api.call("GET", f"documents/{pdf}/pages/1?version=1", 404, "NOT_FOUND")
    api.call("DELETE", f"documents/{pdf}", 404, "NOT_FOUND", headers=FIRST)
    assert api.status()["collection_revision"] == 4


def copies_and_history(api, note):
    copy = api.call("POST", "documents", 201, json=EDIT)["id"]
    assert copy != note
    pair = api.search("ambercrease", mode="lexical")["rankings"]["lexical"]
    assert {h["evidence"]["document_id"] for h in pair} == {copy, note}
    assert len({h["evidence"]["occurrence_id"] for h in pair}) == 2
    api.call("DELETE", f"documents/{copy}", headers=FIRST)
    (survivor,) = api.search("ambercrease", mode="lexical")["rankings"]["lexical"]
    assert survivor["evidence"]["document_id"] == note
    api.citation(survivor)
    assert api.status()["history"] == 1
    for i in range(52):
        api.search(f"practice {i}", mode="lexical", save_history=True)
    entries = api.call("GET", "history?limit=2&offset=1")
    assert entries["total"] == 50
    assert [e["request"]["query"] for e in entries["items"]] == ["practice 50", "practice 49"]
    key = entries["items"][0]["id"]
    assert api.call("DELETE", f"history/{key}")["removed"] == 1
    assert api.call("DELETE", "history")["removed"] == 49
    assert api.status()["collection_revision"] == 6


def lifecycle(path):
    mutation = {}
    with server(path) as (api, startup):
        preview(api)
        start = perf_counter()
        note = api.call("POST", "documents", 201, json=NOTE)["id"]
        mutation["save_note"] = elapsed(start)
        start = perf_counter()
        pdf = api.call("POST", "documents/file", 201, files=PDF)["id"]
        mutation["save_pdf"] = elapsed(start)
        original = api.search("velvetcrease", mode="lexical", save_history=True)
        assert original["returned"]["lexical"] == 1
        assert api.status()["runtime"]["encoder_initializations"] == 0
        before = cite(api, note, pdf)
        runtime = api.runtime()
        assert api.status()["history"] == 1
    with server(path) as (api, restart):
        status = api.status()
        assert status["indexed_revision"] is None and status["runtime"]["query_calls"] == 0
        assert status["history"] == 1 and status["collection_revision"] == 2
        (entry,) = api.call("GET", "history")["items"]
        assert entry["id"] == original["history_id"] and not entry["request"]["save_history"]
        start = perf_counter()
        rebuilt = api.search(CALL)
        first = elapsed(start)
        assert rebuilt["collection_revision"] == 2
        after = cite(api, note, pdf)
        errors = []
        for group, hits in before.items():
            for a, b in zip(hits, after[group], strict=True):
                assert a["evidence"] == b["evidence"] and a["rank"] == b["rank"]
                errors.append(abs(a["score"] - b["score"]))
        assert max(errors) <= 1e-5
        restart_runtime = api.runtime()
        route = f"documents/{note}"
        start = perf_counter()
        change = api.call("PUT", route, headers=FIRST, json=EDIT)
        mutation["replace"] = elapsed(start)
        assert (change["id"], change["version"], change["collection_revision"]) == (note, 2, 3)
        api.call("PUT", route, 412, "STALE_VERSION", headers=FIRST, json=NOTE)
        api.call("GET", route + "/pages/1?version=1", 409, "STALE_CITATION")
        assert not api.search("velvetcrease", mode="lexical")["returned"]["lexical"]
        (hit,) = api.search("ambercrease", mode="lexical")["rankings"]["lexical"]
        assert hit["evidence"]["document_id"] == note and hit["evidence"]["version"] == 2
        api.citation(hit)
        start = perf_counter()
        removed = api.call("DELETE", f"documents/{pdf}", headers=FIRST)
        mutation["delete_pdf"] = elapsed(start)
        assert removed["deleted"] and removed["indexed_revision"] is None
        after_delete(api, note, pdf)
    with server(path) as (api, second):
        after_delete(api, note, pdf)
        api.runtime()
        copies_and_history(api, note)
    with server(path) as (api, third):
        assert api.status()["history"] == 0 and api.status()["collection_revision"] == 6
        assert api.call("GET", "documents")["items"][0]["id"] == note
    return dict(
        mutation_ms=mutation,
        startup_ms=[startup, restart, second, third],
        restart_first_search_ms=first,
        verified_restart_hits=len(errors),
        max_restart_score_delta=max(errors),
        before=runtime,
        after=restart_runtime,
    )


def main():
    from .workspace_parity import parity

    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    with TemporaryDirectory(prefix="vectorseek-") as temp:
        root = Path(temp)
        report = {
            "restart": lifecycle(root / "demo.sqlite3"),
            "faults": json.loads(
                subprocess.check_output([sys.executable, "-P", "-m", "examples.workspace_faults"])
            ),
            "parity": parity(root / "notes.sqlite3"),
        }
        print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
