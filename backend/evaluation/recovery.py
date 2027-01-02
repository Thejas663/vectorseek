"""Test-only fault at exact-index publication, isolated from production launchers."""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from examples.workspace_http import V1, server

from .fixture import require
from .http import COMPARE

OLD = "opalquarry in the old orchard"
DELETED = "cobaltbrook next to the lake"
CURRENT = "juniperhill 🌳\r\nSave the new orchard route."
QUERY = "juniperhill"
MAP = "workspace/projection"


def checkpoint(api, events, step, result, revision, indexed):
    s = api.status()
    r = s["runtime"]
    require(
        s["collection_revision"] == revision
        and s["indexed_revision"] == indexed
        and s["history"] == 0,
        "Unexpected revision or history",
    )
    require(s["documents"] == s["occurrences"] == (2 if revision < 4 else 1), "Durable count drift")
    events.append(
        dict(
            step=step,
            result=result,
            revision=revision,
            indexed=indexed,
            history=s["history"],
            ready=sorted(k for k, v in s["ready"].items() if v),
            vectors=r["vector_builds"],
            exact=r["exact_builds"],
            maps=r["projection_builds"],
            graph=r["graph_builds"],
        )
    )
    return s


def reference(data, hit):
    return dict(
        snapshot_id=data["snapshot_id"],
        collection_revision=data["collection_revision"],
        occurrence_id=hit["evidence"]["occurrence_id"],
    )


def obsolete(api, state):
    api.call("POST", MAP, 409, "STALE_MAP", json={**state["ref"], "query": QUERY})
    api.call("POST", "workspace/occurrence", 409, "STALE_MAP", json=state["ref"])
    api.call("GET", "documents/" + state["kept"] + "/pages/1?version=1", 409, "STALE_CITATION")
    api.call("GET", "documents/" + state["deleted"], 404, "NOT_FOUND")


def durable(api, state):
    route = "documents/" + state["kept"]
    doc = api.call("GET", route)
    require(
        doc["version"] == 2
        and doc["collection_revision"] == 4
        and doc["file_revision"] == state["sha"],
        "Edit was lost",
    )
    require(api.call("GET", route + "/pages/1?version=2")["text"] == CURRENT, "Wrong source")
    require(api.call("GET", "documents")["total"] == 1, "Deleted note returned")
    obsolete(api, state)


def fail_after_vectors(api, workspace, events):
    from app.retrieval import index

    entered, release = Event(), Event()
    proof = []

    def fail(records, matrix):
        # The immutable copy belongs to ExactIndex, which has not yet been built.
        index.validate(matrix, 1)
        proof.append(
            workspace.snapshot.matrix is matrix
            and workspace.snapshot.revision == 4
            and workspace.snapshot.stats.recomputed_vectors == 1
            and workspace.snapshot.exact is None
            and records[0].excerpt == CURRENT
        )
        entered.set()
        require(release.wait(20), "Build barrier timeout")
        raise RuntimeError("deliberate constructor failure")

    with patch.object(index, "ExactIndex", side_effect=fail), ThreadPoolExecutor(1) as pool:
        response = pool.submit(
            api.client.post, V1 + "search", json={**COMPARE, "query": QUERY, "save_history": True}
        )
        try:
            require(entered.wait(45) and proof == [True], "Did not reach exact constructor")
            api.call("POST", "search", 503, "WORKSPACE_BUSY", json={"query": QUERY})
            api.call("GET", "health")
        finally:
            release.set()
        failed = response.result(timeout=30)
    err = failed.json()
    require(
        failed.status_code == 503
        and failed.headers["retry-after"] == "1"
        and err["code"] == "INDEX_UNAVAILABLE"
        and set(err) == {"code", "message", "retry_after"},
        "Unexpected publication failure",
    )
    api.call("GET", "health")
    s = checkpoint(
        api, events, "after vectors, before publication", "503 INDEX_UNAVAILABLE", 4, None
    )
    require(
        not any(s["ready"].values())
        and s["runtime"]["vector_builds"] == 2
        and s["runtime"]["exact_builds"] == 1,
        "Partial snapshot published",
    )


def scenario(api, workspace, events):
    ids = []
    for i, text in enumerate([OLD, DELETED], 1):
        saved = api.call("POST", "documents", 201, json=dict(title=f"Trail {i}", text=text))
        require(
            saved["version"] == 1 and saved["collection_revision"] == i, "Wrong initial version"
        )
        ids.append(saved["id"])
    kept, deleted = ids
    before = api.search("opalquarry", **COMPARE)
    hit = before["rankings"]["lexical"][0]
    api.citation(hit)
    ref = reference(before, hit)
    initial = api.call("POST", MAP, json={**ref, "query": "opalquarry"})
    require({p["document_id"] for p in initial["points"]} == set(ids), "Missing starting point")
    checkpoint(api, events, "two notes, Compare and map", 200, 2, 2)

    def etag(uid):
        response = api.client.get(V1 + "documents/" + uid)
        require(
            response.status_code == 200 and response.headers["etag"] == '"1"', "Missing strong ETag"
        )
        return {"If-Match": response.headers["etag"]}

    old = etag(kept)
    route = "documents/" + kept
    change = dict(title="Updated trail", text=CURRENT)
    replacement = api.call("PUT", route, headers=old, json=change)
    require(replacement["version"] == 2, "Version did not advance")
    checkpoint(api, events, "replace", 200, 3, None)
    api.call("PUT", route, 412, "STALE_VERSION", headers=old, json=change)
    api.call("DELETE", "documents/" + deleted, headers=etag(deleted))
    checkpoint(api, events, "delete", 200, 4, None)
    state = dict(kept=kept, deleted=deleted, ref=ref, sha=api.call("GET", route)["file_revision"])
    durable(api, state)
    fail_after_vectors(api, workspace, events)
    durable(api, state)
    return state


def verify(api, state, events, *, same):
    durable(api, state)
    result = api.search(QUERY, **COMPARE)
    s = checkpoint(api, events, "retry Compare", 200, 4, 4)
    require(
        all(s["ready"][m] for m in ("lexical", "semantic", "hybrid", "compare"))
        and not s["ready"]["hnsw"],
        "Incorrect exact readiness",
    )
    require(
        s["runtime"]["vector_builds"] == (3 if same else 1)
        and s["runtime"]["exact_builds"] == (2 if same else 1),
        "Unexpected rebuild count",
    )
    require(result["snapshot_id"] != state["ref"]["snapshot_id"], "Reused a stale snapshot")
    hit = result["rankings"]["lexical"][0]
    evidence = hit["evidence"]
    require(
        evidence["document_id"] == state["kept"] != state["deleted"]
        and evidence["version"] == 2
        and evidence["file_revision"] == state["sha"]
        and evidence["excerpt"] == CURRENT
        and evidence["occurrence_id"] != state["ref"]["occurrence_id"],
        "Stale evidence",
    )
    api.citation(hit)
    ref = reference(result, hit)
    require(
        api.call("POST", "workspace/occurrence", json=ref) == evidence, "Lost occurrence identity"
    )
    for text in ("opalquarry", "cobaltbrook"):
        require(api.search(text, mode="lexical")["rankings"]["lexical"] == [], "Obsolete keyword")
    if same:
        with patch("app.retrieval.projection.fit", side_effect=ValueError("failed fit")):
            api.call("POST", MAP, 503, "MAP_UNAVAILABLE", json={**ref, "query": QUERY})
        checkpoint(api, events, "projection fault", "503 MAP_UNAVAILABLE", 4, 4)
        require(
            api.search(QUERY, **COMPARE)["rankings"] == result["rankings"], "Fit damaged ranking"
        )
    for payload in [
        result,
        api.search("cobaltbrook", **COMPARE),
        api.search("opalquarry", mode="semantic"),
        api.search("cobaltbrook", mode="hybrid", alpha=0.5),
        api.search("cobaltbrook", index="hnsw"),
    ]:
        require(
            payload["collection_revision"] == 4 and payload["snapshot_id"] == ref["snapshot_id"],
            "Mixed revision",
        )
        for mode, values in payload["rankings"].items():
            if mode == "lexical" and payload is not result:
                require(not values, "Stale lexical match")
            else:
                require([h["evidence"] for h in values] == [evidence], "Deleted or obsolete result")
    mapped = api.call("POST", MAP, json={**ref, "query": QUERY})
    require(
        [(p["document_id"], p["version"], p["occurrence_id"]) for p in mapped["points"]]
        == [(state["kept"], 2, evidence["occurrence_id"])],
        "Stale map",
    )
    obsolete(api, state)
    final = checkpoint(api, events, "current graph, map and citation", 200, 4, 4)
    require(
        all(final["ready"].values())
        and final["runtime"]["projection_builds"] == (2 if same else 1),
        "Unexpected final readiness",
    )


def child(same):
    from examples.workspace_faults import controlled

    db = Path.cwd() / "recovery.db"
    require(not db.exists(), "Refuse existing database")
    events = []
    with controlled(db) as (api, workspace):
        state = scenario(api, workspace, events)
        if same:
            verify(api, state, events, same=True)
    Path("handoff.json").write_text(json.dumps([state, events]))


def run(output):
    for label in ["same", "restart"]:
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            subprocess.run(
                [sys.executable, "-P", "-m", "evaluation.recovery", label],
                cwd=path,
                check=True,
                timeout=150,
            )
            state, events = json.loads((path / "handoff.json").read_bytes())
            if label == "restart":
                # The process which failed has exited without any intervening search.
                with server(path / "recovery.db") as (api, _):
                    status = checkpoint(api, events, "new process", 200, 4, None)
                    require(not any(status["ready"].values()), "Restart retained a partial build")
                    verify(api, state, events, same=False)
            (output / (label + ".json")).write_text(
                json.dumps(dict(deleted_id=state["deleted"], events=events), indent=2) + "\n"
            )
            print(label, json.dumps(events))


if __name__ == "__main__":
    child(sys.argv[1] == "same")
