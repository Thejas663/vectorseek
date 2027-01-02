"""Controlled failures in an owned loopback server. No debug routes or production switches."""

import json
import socket
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter
from unittest.mock import patch

import uvicorn

from app.core.config import Settings
from app.main import create_app
from app.retrieval import encoder, weights

from .workspace_http import FIRST, connection, elapsed

NOTE = {"title": "Training", "text": "velvetcrease"}
OTHER = {"title": "Other", "text": "ambercrease"}
QUERY = {"query": "batting"}


@contextmanager
def controlled(path, *, port=0, origin=None):
    options = {"cors_origins": (origin,)} if origin else {}
    app = create_app(Settings(_env_file=None, workspace_enabled=True, workspace_db=path, **options))
    server = uvicorn.Server(
        uvicorn.Config(app, access_log=False, log_level="error", log_config=None)
    )
    with socket.socket() as sock:
        # A disposable browser build keeps its API origin across process restarts.
        if port:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))
        sock.listen()
        thread = Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            with connection(sock.getsockname()[1], thread.is_alive) as api:
                yield api, app.state.worker.workspace
        finally:
            server.should_exit = True
            thread.join(timeout=30)
            assert not thread.is_alive()


@contextmanager
def paused_build(api, workspace):
    entered, release = Event(), Event()
    original = workspace._vectors

    def pause(state):
        entered.set()
        assert release.wait(timeout=15)
        original(state)

    with patch.object(workspace, "_vectors", pause), ThreadPoolExecutor(1) as client:
        response = client.submit(api.client.post, "/api/v1/search", json=QUERY)
        response.add_done_callback(lambda _: entered.set())
        try:
            assert entered.wait(timeout=45)
            if response.done():
                raise AssertionError(f"Build exited before barrier: {response.result().text[:240]}")
            yield response
        finally:
            release.set()


def rollback(api, path, route):
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        db.execute("BEGIN IMMEDIATE")
        start = perf_counter()
        api.call("POST", "documents", 503, "STORAGE_BUSY", json=OTHER)
        blocked = elapsed(start)
        db.rollback()
        db.execute("""CREATE TRIGGER abort_page BEFORE INSERT ON pages
            BEGIN SELECT RAISE(ABORT,'sensitive'); END""")
        api.call("PUT", route, 503, "STORAGE_UNAVAILABLE", headers=FIRST, json=OTHER)
        db.execute("DROP TRIGGER abort_page")
    assert api.status()["collection_revision"] == 1
    assert api.call("GET", route + "/pages/1?version=1")["text"] == NOTE["text"]
    return blocked


def faults(path):
    with controlled(path) as (api, workspace):
        uid = api.call("POST", "documents", 201, json=NOTE)["id"]
        route = f"documents/{uid}"
        blocked = rollback(api, path, route)
        # The encoder imports DIRECTORY by value. Restore both bindings on exit.
        missing = path.parent / "absent"
        with (
            patch.object(weights, "DIRECTORY", missing),
            patch.object(encoder, "DIRECTORY", missing),
        ):
            api.call("POST", "search", 503, "MODEL_UNAVAILABLE", json=QUERY)
            assert api.search("velvetcrease", mode="lexical")["returned"]["lexical"] == 1
        assert api.status()["runtime"]["encoder_initializations"] == 0
        with paused_build(api, workspace) as first:
            api.call("POST", "search", 503, "WORKSPACE_BUSY", json=QUERY)
            api.call("PUT", route, 503, "WORKSPACE_BUSY", headers=FIRST, json=OTHER)
            start = perf_counter()
            api.call("GET", "health")
            health = elapsed(start)
        assert (
            first.result().status_code == 200 and first.result().json()["collection_revision"] == 1
        )
        assert api.runtime()["query_calls"] == 1
        copy = api.call("POST", "documents", 201, json=OTHER)["id"]
        with paused_build(api, workspace) as delayed:
            # Simulate a second connection committing while the old revision is being built.
            assert workspace.db.delete(uid, 1).collection_revision == 3
        assert (
            delayed.result().status_code == 503
            and delayed.result().json()["code"] == "REVISION_CHANGED"
        )
        assert api.status()["indexed_revision"] is None
        assert api.search("batting")["collection_revision"] == 3
        deleted = api.call("POST", "documents", 201, json=NOTE)["id"]
        assert api.search("batting")["returned"]["semantic"] == 2
        committed = api.call("DELETE", f"documents/{deleted}", headers=FIRST)
        assert committed["collection_revision"] == 5 and committed["indexed_revision"] is None
        with patch.object(workspace, "_vectors", side_effect=RuntimeError("private")):
            api.call(
                "POST", "search", 503, "INDEX_UNAVAILABLE", json={**QUERY, "save_history": True}
            )
            status = api.status()
            assert status["collection_revision"] == 5 and status["documents"] == 1
            assert status["indexed_revision"] is None and status["history"] == 0
        for options in ({"mode": "compare"}, {"index": "hnsw"}):
            result = api.search("ambercrease", **options)
            assert result["collection_revision"] == 5
            for hits in result["rankings"].values():
                assert [h["evidence"]["document_id"] for h in hits] == [copy]
        return dict(
            lock_wait_ms=blocked,
            health_during_build_ms=health,
            recovered_revision=result["collection_revision"],
            runtime=api.runtime(),
        )


if __name__ == "__main__":
    with TemporaryDirectory(prefix="vectorseek-faults-") as temp:
        print(json.dumps(faults(Path(temp) / "faults.sqlite3")))
