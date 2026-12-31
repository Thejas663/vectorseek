"""Real, pinned tokenizer and CPU retrieval behind the HTTP boundary."""

from hashlib import sha256

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from examples.file_samples import coaching_pdf

BASE = "/api/v1/"
SEARCH = BASE + "search"
DOCS = BASE + "documents"
FIRST = {"If-Match": '"1"'}
STATUS = BASE + "workspace/status"


def workspace(path):
    return TestClient(
        create_app(Settings(_env_file=None, workspace_db=path, workspace_enabled=True))
    )


def test_multipart_replacement_versions_and_identity(tmp_path):
    with workspace(tmp_path / "a.db") as api:
        origin = {"Origin": "http://localhost:3000"}
        files = {"file": ("tips.md", b"# Practice\r\nCall early.", "text/markdown")}
        response = api.post(DOCS + "/file", files=files, headers=origin)
        assert response.status_code == 201 and response.headers["etag"] == '"1"'
        assert "ETag" in response.headers["access-control-expose-headers"]
        uid = response.json()["id"]
        url = DOCS + "/" + uid
        old = api.get(url).json()
        assert (
            old["kind"] == "markdown"
            and old["file_revision"] == sha256(files["file"][1]).hexdigest()
        )
        assert "text" not in api.get(DOCS + "?limit=1").json()["items"][0]
        changed = api.put(url + "/file", files=files, data={"title": "Edited"}, headers=FIRST)
        assert changed.headers["etag"] == '"2"'
        newer = api.get(url).json()
        assert newer["version"] == 2 and newer["title"] == "Edited"
        assert newer["file_id"] == old["file_id"] and newer["file_revision"] == old["file_revision"]
        assert api.delete(url, headers=FIRST).status_code == 412
        assert api.get(url + "/pages/1?version=1").status_code == 409
        assert api.get(url + "/pages/0").status_code == 404
        second = {"If-Match": '"2"'}
        for name, body, code in (
            ("bad.png", b"x", 415),
            ("bad.txt", b"\xff", 422),
            ("bad.pdf", b"%PDF-incomplete", 422),
        ):
            r = api.put(url + "/file", files={"file": (name, body)}, headers=second)
            assert r.status_code == code
            assert api.get(url).json() == newer
        pdf = {"file": ("new.pdf", coaching_pdf(), "application/pdf")}
        assert api.put(url + "/file", files=pdf, headers=second).json()["collection_revision"] == 3
        doc = api.get(url).json()
        assert doc["page_count"] == 3 and doc["id"] == uid and doc["version"] == 3
        assert doc["file_id"] == old["file_id"] and doc["file_revision"] != old["file_revision"]
        assert api.get(STATUS).json()["runtime"]["document_calls"] == 0


def test_real_token_limits_children_and_unicode_restart(tmp_path):
    path = tmp_path / "a.db"
    text = "\ufeffಕನ್ನಡ  खेलो 🏏 Cafe\u0301\r\n" + ("x " * 270) + "scarlet telescope"
    with workspace(path) as api:
        saved = api.post(DOCS, json={"title": "Overflow", "text": text}).json()
        detail = api.get(DOCS + "/" + saved["id"]).json()
        assert detail["occurrences"] == 2 and detail["passages"] == 1
        assert api.post(SEARCH, json={"query": "x " * 255}).json()["code"] == "INVALID_QUERY"
        assert api.get(STATUS).json()["indexed_revision"] is None
        assert api.post(SEARCH, json={"query": "x " * 254, "mode": "lexical"}).status_code == 200
        request = {"query": "scarlet telescope", "mode": "lexical", "explain": True}
        result = api.post(SEARCH, json=request).json()
        (last,) = result["rankings"]["lexical"]
        evidence = last["evidence"]
        assert evidence["child_id"] and evidence["source_start"] > 0
        assert text[evidence["source_start"] : evidence["source_end"]] == evidence["excerpt"]
        assert evidence["excerpt"].endswith("scarlet telescope")
        assert api.get(STATUS).json()["runtime"]["encoder_initializations"] == 0
        assert api.get(BASE + "history").json()["total"] == 0
    with workspace(path) as api:
        assert api.post(SEARCH, json=request).json()["rankings"] == result["rankings"]
        assert api.get(DOCS + "/" + saved["id"] + "/pages/1?version=1").json()["text"] == text


def test_modes_share_real_vectors_and_preserve_endpoints(tmp_path):
    with workspace(tmp_path / "a.db") as api:
        for title, text in (("First", "Run early."), ("Next", "Watch the ball.")):
            assert api.post(DOCS, json={"title": title, "text": text}).status_code == 201

        def search(**options):
            r = api.post(SEARCH, json={"query": "run", "explain": True, **options})
            assert r.status_code == 200 and r.json()["collection_revision"] == 2
            return r.json()

        graph = search(index="hnsw", ef_search=1)
        assert graph["ef_search"] == 2
        assert not api.get(STATUS).json()["ready"]["hybrid"]
        assert search(index="hnsw")["ef_search"] == 32
        assert search(index="hnsw", ef_search=97)["ef_search"] == 97
        combined = search(mode="compare", save_history=True)
        assert combined["returned"] == {"lexical": 1, "semantic": 2, "hybrid": 2}
        for alpha, name in enumerate(("lexical", "semantic")):
            standalone = search(mode=name)["rankings"][name]
            endpoint = search(mode="hybrid", alpha=alpha)["rankings"]["hybrid"]

            def scores(rows):
                return [(h["score_type"], h["score"], h["evidence"]) for h in rows]

            assert scores(endpoint) == scores(standalone) == scores(combined["rankings"][name])
        for hit in combined["rankings"]["hybrid"]:
            e = hit["explanation"]
            assert e["hybrid_rank"] == hit["rank"] and e["semantic_rank"] in (1, 2)
            assert hit["score"] == pytest.approx(e["lexical_weighted"] + e["semantic_weighted"])
            assert e["bm25"] == pytest.approx(sum(t["contribution"] for t in e["matches"]))
        absent = search(mode="compare", query="velvetcrease")
        assert absent["returned"]["lexical"] == 0 and absent["warnings"]
        status = api.get(STATUS).json()
        runtime = status["runtime"]
        assert runtime["encoder_initializations"] == runtime["vector_builds"] == 1
        assert runtime["exact_builds"] == runtime["graph_builds"] == runtime["document_calls"] == 1
        assert runtime["query_calls"] == 8 and status["history"] == 1
        (entry,) = api.get(BASE + "history").json()["items"]
        assert entry["id"] == combined["history_id"] and not entry["request"]["save_history"]
        assert api.post(SEARCH, json=entry["request"]).json()["history_id"] is None
        assert api.delete(BASE + "history").json()["removed"] == 1
        assert api.get(STATUS).json()["indexed_revision"] == 2


def test_real_aggregate_record_limit(tmp_path):
    note = {
        "title": "Small windows",
        "text": "x" * 1024,
        "config": {"max_chunk_chars": 1, "overlap_chars": 0},
    }
    with workspace(tmp_path / "limit.db") as api:
        for _ in range(8):
            saved = api.post(DOCS, json=note)
            assert saved.status_code == 201
        url = DOCS + "/" + saved.json()["id"]
        assert api.put(url, json=note, headers=FIRST).status_code == 200
        too_many = api.post(DOCS, json={"title": "Ninth", "text": "extra"})
        assert too_many.status_code == 409 and too_many.json()["code"] == "QUOTA_EXCEEDED"
        status = api.get(STATUS).json()
        assert status["occurrences"] == 8192 and status["collection_revision"] == 9
        assert status["runtime"]["encoder_initializations"] == 0
