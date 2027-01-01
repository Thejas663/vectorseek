"""Numerical degeneracies, real encoder, immutable workspace and read admission."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.retrieval import projection
from app.workspace import map as maps

DOCS = "/api/v1/documents"
SEARCH = "/api/v1/search"
MAP = "/api/v1/workspace/projection"
READ = "/api/v1/workspace/occurrence"
STATUS = "/api/v1/workspace/status"
TEXT = "Pear 🍐\r\nPear 🍐"
FIRST = {"If-Match": '"1"'}


def workspace(path):
    return TestClient(
        create_app(Settings(_env_file=None, workspace_enabled=True, workspace_db=path))
    )


def add(api, title):
    reply = api.post(DOCS, json=dict(title=title, text=TEXT))
    assert reply.status_code == 201
    return DOCS + "/" + reply.json()["id"]


def request(api, query="pear pear", alpha=0.5):
    reply = api.post(
        SEARCH, json=dict(query=query, mode="compare", top_k=20, alpha=alpha, explain=True)
    )
    assert reply.status_code == 200
    data = reply.json()
    return data["rankings"], dict(
        collection_revision=data["collection_revision"],
        snapshot_id=data["snapshot_id"],
        occurrence_id=data["rankings"]["semantic"][0]["evidence"]["occurrence_id"],
    )


def project(api, ref):
    reply = api.post(MAP, json={**ref, "query": " pear pear "})
    assert reply.status_code == 200
    assert reply.headers["cache-control"] == "no-store"
    return reply.json()


def stale(api, ref):
    for url, payload in [(MAP, {**ref, "query": "pear"}), (READ, ref)]:
        reply = api.post(url, json=payload)
        assert reply.status_code == 409 and reply.json()["code"] == "STALE_MAP"


@pytest.mark.parametrize("count", [0, 1, 9])
def test_no_variation(count):
    x = np.zeros((count, 384), dtype=np.float32)
    x[:, 0] = 1
    model = projection.fit(x)
    assert model.positions.shape == (count, 2)
    for a in (model.shares, model.axes, model.positions):
        assert not a.flags.writeable and not a.any()


def test_rank_one_and_duplicate_weight():
    x = np.eye(3, 384, dtype=np.float32)
    rows = x[[0, 1, 1]]
    original = rows.copy()
    model = projection.fit(rows)
    np.testing.assert_array_equal(original, rows)
    np.testing.assert_allclose(model.mean[:2], [1 / 3, 2 / 3])
    np.testing.assert_allclose(model.shares, [1, 0])
    np.testing.assert_allclose(model.axes[:2, 0], [2**-0.5, -(2**-0.5)])
    np.testing.assert_array_equal(model.positions[1], model.positions[2])
    assert model.transform(x[2:])[1] == 0
    rows[0, 0] = np.nan
    with pytest.raises(ValueError):
        projection.fit(rows)


def test_repeated_roots_have_fixed_orientation():
    x = np.eye(3, 384, dtype=np.float32)
    for rows in [np.vstack([x, -x]), np.vstack([-x[::-1], x[::-1]])]:
        fit = projection.fit(rows)
        np.testing.assert_allclose(fit.shares, [1 / 3, 1 / 3])
        np.testing.assert_allclose(fit.axes, x[:2].T, atol=1e-12)


def test_selection_budget():
    keys = [str(i) for i in range(400)]
    required = {"398", "399"}
    selected = projection.sample(keys, required)
    assert len(selected) == 256 and required <= selected
    assert selected == projection.sample(keys[::-1], required)
    with pytest.raises(ValueError):
        projection.sample(keys, {"missing"})


def test_duplicate_scores_pages_and_lazy_fit(tmp_path):
    with workspace(tmp_path / "a.db") as api:
        for title in ["First", "Second"]:
            add(api, title)
        lex = api.post(SEARCH, json=dict(mode="lexical", query="pear", explain=True)).json()
        ref = dict(
            collection_revision=2,
            snapshot_id=lex["snapshot_id"],
            occurrence_id=lex["rankings"]["lexical"][0]["evidence"]["occurrence_id"],
        )
        stale(api, ref)
        assert api.get(STATUS).json()["runtime"]["encoder_initializations"] == 0
        rows, ref = request(api)
        assert rows["hybrid"][0]["score"] == rows["hybrid"][1]["score"] == 0.5
        assert api.get(STATUS).json()["runtime"]["projection_builds"] == 0
        for hit in rows["semantic"]:
            e = hit["explanation"]
            assert e["semantic_normalized"] == 0 and e["lexical_normalized"] == 1
            (term,) = e["matches"]
            assert term["tf"] == term["df"] == 2
        result = project(api, ref)
        assert result["variance"] == [0, 0] and result["count"] == 2
        assert len({p["document_id"] for p in result["points"]}) == 2
        assert all(p["xy"] == [0, 0] for p in result["points"])
        for point, hit in zip(result["points"], rows["semantic"], strict=True):
            reply = api.post(READ, json={**ref, "occurrence_id": point["occurrence_id"]})
            assert reply.json() == hit["evidence"] and reply.headers["cache-control"] == "no-store"
            assert reply.json()["excerpt"] == TEXT
        other, ref2 = request(api, alpha=0.75)
        assert project(api, ref2)["points"] == result["points"]
        assert other["hybrid"][0]["score"] == 0.25
        missing, _ = request(api, "quartz")
        assert not missing["lexical"]
        assert [h["evidence"] for h in missing["hybrid"]] == [
            h["evidence"] for h in missing["semantic"]
        ]
        assert missing["hybrid"][0]["explanation"]["lexical_rank"] is None
        status = api.get(STATUS).json()
        assert status["runtime"]["projection_builds"] == 1 and status["history"] == 0


def test_fit_failure_busy_recovery_and_caps(tmp_path, monkeypatch):
    with workspace(tmp_path / "a.db") as api:
        add(api, "First")
        rows, ref = request(api)
        stale(api, {**ref, "occurrence_id": "foreign"})
        assert api.post(MAP, json={**ref, "query": "x " * 255}).status_code == 422
        assert api.post(MAP, json={**ref, "query": "x", "include": ["foreign"]}).status_code == 409
        assert api.get(STATUS).json()["runtime"]["query_calls"] == 1
        ready, release = Event(), Event()

        def fail(rows):
            ready.set()
            release.wait(5)
            raise np.linalg.LinAlgError

        with monkeypatch.context() as m, ThreadPoolExecutor(1) as pool:
            m.setattr(projection, "fit", fail)
            pending = pool.submit(api.post, MAP, json={**ref, "query": "pear"})
            try:
                assert ready.wait(5)
                assert api.get("/api/v1/health").status_code == 200
                busy = api.get(STATUS)
                assert busy.status_code == 503 and busy.json()["code"] == "WORKSPACE_BUSY"
            finally:
                release.set()
            reply = pending.result()
            assert reply.status_code == 503 and reply.json()["code"] == "MAP_UNAVAILABLE"
        assert request(api) == (rows, ref)
        with monkeypatch.context() as m:
            m.setattr(maps, "MAP_BYTES", 1)
            assert api.post(MAP, json={**ref, "query": "pear"}).status_code == 413
        assert project(api, ref)["count"] == 1
        assert api.get(STATUS).json()["runtime"]["projection_builds"] == 1


def test_identity_after_edit_file_replacement_restart_delete(tmp_path):
    path = tmp_path / "a.db"
    with workspace(path) as api:
        doc = add(api, "First")
        _, ref = request(api)
        project(api, ref)
        assert (
            api.put(doc, json=dict(title="Pear", text="Harvest"), headers=FIRST).status_code == 200
        )
        stale(api, ref)
        _, ref = request(api)
        assert project(api, ref)["points"][0]["version"] == 2
        files = {"file": ("tree.txt", b"Pear orchard", "text/plain")}
        assert api.put(doc + "/file", files=files, headers={"If-Match": '"2"'}).status_code == 200
        stale(api, ref)
        _, ref = request(api)
        assert project(api, ref)["points"][0]["version"] == 3
        assert api.get(STATUS).json()["runtime"]["projection_builds"] == 3
    with workspace(path) as api:
        stale(api, ref)
        _, new = request(api)
        assert new["snapshot_id"] != ref["snapshot_id"]
        stale(api, ref)
        project(api, new)
        assert api.delete(doc, headers={"If-Match": '"3"'}).is_success
        stale(api, new)
        assert api.get(doc + "/pages/1?version=3").status_code == 404


def test_sampled_map_keeps_pins_and_full_ranks(tmp_path):
    with workspace(tmp_path / "large.db") as api:
        note = dict(
            title="Repeats",
            text=" ".join(["pear"] * 280),
            config=dict(max_chunk_chars=4, overlap_chars=0),
        )
        reply = api.post(DOCS, json=note)
        assert reply.status_code == 201
        rows, ref = request(api)
        snapshot = api.app.state.worker.workspace.snapshot
        keys = sorted(snapshot.lexical.records)
        assert len(keys) == 280
        hits = {h["evidence"]["occurrence_id"] for ranking in rows.values() for h in ranking}
        pinned = {**ref, "occurrence_id": keys[-1], "include": sorted(hits)}
        data = project(api, pinned)
        assert data["sampled"] and data["displayed"] == 256 and data["count"] == 280
        assert data["points"][-1]["semantic_rank"] == 280
        assert (hits | {keys[-1]}) <= {p["occurrence_id"] for p in data["points"]}
        assert project(api, pinned)["points"] == data["points"]
        assert snapshot.geometry.positions.shape == (280, 2)


def test_incompatible_embedding_signature_drops_geometry(tmp_path):
    with workspace(tmp_path / "a.db") as api:
        add(api, "Note")
        _, ref = request(api)
        project(api, ref)
        service = api.app.state.worker.workspace
        service.snapshot.signature = "obsolete-encoding"
        stale(api, ref)
        assert service.snapshot is None
        _, fresh = request(api)
        project(api, fresh)
        assert fresh["snapshot_id"] != ref["snapshot_id"]
        assert api.get(STATUS).json()["runtime"]["projection_builds"] == 2


def test_size_rejection_precedes_history_commit(tmp_path, monkeypatch):
    from app.workspace import service

    with workspace(tmp_path / "a.db") as api:
        add(api, "First")
        payload = {"mode": "compare", "query": "pear"}
        lean = api.post(SEARCH, json=payload)
        rich = api.post(SEARCH, json={**payload, "explain": True})
        cap = (len(lean.content) + len(rich.content)) // 2
        assert len(lean.content) < cap < len(rich.content)
        monkeypatch.setattr(service, "SEARCH_BYTES", cap)
        failed = api.post(SEARCH, json={**payload, "explain": True, "save_history": True})
        assert failed.status_code == 413 and failed.json()["code"] == "RESULT_TOO_LARGE"
        assert api.post(SEARCH, json=payload).json()["rankings"] == lean.json()["rankings"]
        assert api.get(STATUS).json()["history"] == 0
