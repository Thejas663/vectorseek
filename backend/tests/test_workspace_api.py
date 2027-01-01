"""Transport, privacy and admission checks, including on a preview-only install."""

import asyncio
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

V1 = "/api/v1/"
PRIVATE = "private-input"
NOTE = {"title": "Training", "text": PRIVATE}
ORIGIN = "http://localhost:3000"


def settings(path, enabled=True):
    return Settings(_env_file=None, workspace_enabled=enabled, workspace_db=path)


@pytest.fixture
def api(tmp_path):
    with TestClient(create_app(settings(tmp_path / "data.sqlite3"))) as client:
        yield client


def error(response, status, code):
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    assert set(response.json()) == {"code", "message", "retry_after"}
    assert response.json()["code"] == code and PRIVATE not in response.text


def test_workspace_opt_in(tmp_path):
    path = tmp_path / "data.sqlite3"
    with TestClient(create_app(settings(path, False))) as client:
        assert client.get(V1 + "workspace/status").json() == {"enabled": False}
        assert client.post(V1 + "documents", json=NOTE).status_code == 404
        assert client.post(V1 + "ingestion/preview", json=NOTE).status_code == 200
    assert not path.exists()


def test_startup_failure_is_safe(tmp_path, caplog):
    path = tmp_path / PRIVATE
    path.write_bytes(b"broken")
    with TestClient(create_app(settings(path))) as api:
        error(api.get(V1 + "workspace/status"), 503, "STORAGE_UNAVAILABLE")
        error(api.post(V1 + "documents", json=NOTE), 503, "STORAGE_UNAVAILABLE")
        assert api.get(V1 + "health").status_code == 200
    assert path.read_bytes() == b"broken" and PRIVATE not in caplog.text


def test_openapi(api):
    paths = api.get("/openapi.json").json()["paths"]
    file = paths[V1 + "documents/file"]["post"]["requestBody"]["content"]["multipart/form-data"]
    assert set(file["schema"]["properties"]) == {
        "file",
        "title",
        "max_chunk_chars",
        "overlap_chars",
    }
    header = paths[V1 + "documents/{uid}"]["delete"]["parameters"][-1]
    assert header["name"] == "If-Match" and header["required"]
    assert paths[V1 + "search"]["post"]["responses"]["200"]["content"]["application/json"][
        "schema"
    ]["$ref"].endswith("/SearchResponse")


@pytest.mark.parametrize(
    "options",
    [
        {"query": " "},
        {"query": " " * 4096 + "a"},
        {"query": "\x01"},
        {"query": 42},
        {"top_k": 0},
        {"top_k": True},
        {"top_k": 21},
        {"index": "hnsw", "mode": "hybrid"},
        {"index": "hnsw", "mode": "compare"},
        {"index": "hnsw", "mode": "lexical"},
        {"alpha": 0.5},
        {"alpha": 1.1, "mode": "compare"},
        {"mode": "hybrid", "alpha": -1},
        {"mode": "hybrid", "alpha": "NaN"},
        {"ef_search": 5},
        {"index": "hnsw", "ef_search": 8193},
        {"save_history": 1},
        {PRIVATE: PRIVATE},
    ],
)
def test_invalid_search_before_tokenizer_or_index(api, options):
    error(api.post(V1 + "search", json={"query": PRIVATE, **options}), 422, "INVALID_REQUEST")
    assert api.app.state.worker.workspace.budget is None
    assert api.get(V1 + "workspace/status").json()["history"] == 0


def test_json_body_errors_and_privacy(api, caplog):
    headers = {"Content-Type": "application/json"}
    for raw, status, code in [
        ('{"query":"private-input"', 400, "MALFORMED_JSON"),
        ('{"query":"private-input","mode":"hybrid","alpha":NaN}', 422, "INVALID_REQUEST"),
        ('{"query":"private-input","mode":"hybrid","alpha":1e999}', 422, "INVALID_REQUEST"),
        ("x" * (512 * 1024 + 1), 413, "REQUEST_TOO_LARGE"),
    ]:
        error(api.post(V1 + "search", content=raw, headers=headers), status, code)
    error(api.post(V1 + "documents", content=PRIVATE), 415, "JSON_REQUIRED")
    error(api.post(V1 + "documents", json={**NOTE, "source_id": PRIVATE}), 422, "INVALID_REQUEST")
    error(api.post(V1 + "documents", json={**NOTE, "text": "x" * 100001}), 422, "INVALID_REQUEST")
    assert PRIVATE not in caplog.text


def test_multipart_errors_and_privacy(api, caplog):
    url = V1 + "documents/file"
    error(
        api.post(url, headers={"Content-Type": "multipart/form-data"}, content=PRIVATE),
        400,
        "INVALID_MULTIPART",
    )
    files = {"file": ("run.txt", b"run", "text/plain")}
    error(api.post(url, files=files, data={"source_id": PRIVATE}), 422, "INVALID_REQUEST")
    error(api.post(url, files=files, data={"overlap_chars": PRIVATE}), 422, "INVALID_CONFIG")
    error(
        api.post(url, files={"file": ("test.txt", b"a" * (5 * 1024**2 + 1))}), 413, "FILE_TOO_LARGE"
    )
    assert PRIVATE not in caplog.text


@pytest.mark.parametrize(
    ("value", "status", "code"),
    [
        (None, 428, "VERSION_REQUIRED"),
        ("1", 400, "INVALID_VERSION"),
        ("*", 400, "INVALID_VERSION"),
        ('W/"1"', 400, "INVALID_VERSION"),
        ('"0"', 400, "INVALID_VERSION"),
        ('"1","2"', 400, "INVALID_VERSION"),
        ('"1"', 404, "NOT_FOUND"),
    ],
)
def test_write_preconditions(api, value, status, code):
    headers = {"If-Match": value} if value else {}
    error(api.delete(V1 + "documents/no-such-id", headers=headers), status, code)


def test_origins(api):
    for method in ("POST", "PUT", "DELETE"):
        headers = {
            "Origin": ORIGIN,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "if-match,content-type",
        }
        r = api.options(V1 + "documents/key", headers=headers)
        assert r.status_code == 200 and r.headers["access-control-allow-origin"] == ORIGIN
        headers["Origin"] = "https://untrusted.example"
        assert api.options(V1 + "documents/key", headers=headers).status_code == 400
        error(
            api.request(
                method,
                V1 + ("documents" if method == "POST" else "documents/key"),
                headers=headers,
                json=NOTE,
            ),
            403,
            "ORIGIN_DENIED",
        )
    error(
        api.post(
            V1 + "documents/file", headers={"Origin": "null"}, files={"file": ("x.txt", b"hello")}
        ),
        403,
        "ORIGIN_DENIED",
    )
    error(
        api.post(V1 + "documents", headers={"Host": "untrusted.example"}, json=NOTE),
        403,
        "ORIGIN_DENIED",
    )
    assert api.get(V1 + "documents").json()["total"] == 0


def test_missing_tokenizer_and_safe_pagination(api, monkeypatch):
    def missing():
        raise ImportError(PRIVATE)

    monkeypatch.setattr("app.workspace.service.tokenizer_budget", missing)
    error(api.post(V1 + "search", json={"query": PRIVATE}), 503, "TOKENIZER_UNAVAILABLE")
    error(api.post(V1 + "documents", json=NOTE), 503, "TOKENIZER_UNAVAILABLE")
    error(api.get(V1 + "documents?limit=51"), 422, "INVALID_REQUEST")
    error(api.get(V1 + "history?offset=-1"), 422, "INVALID_REQUEST")
    error(api.delete(V1 + "history/4"), 404, "NOT_FOUND")
    assert api.get(V1 + "workspace/status").json()["collection_revision"] == 0


def test_cancelled_request_cannot_queue_more_work(tmp_path):
    from app.api.v1.workspace import Worker
    from app.workspace.errors import Failure

    async def exercise():
        worker = Worker(settings(tmp_path / "notes.db"))
        entered, release = Event(), Event()

        def hold():
            entered.set()
            release.wait(timeout=10)

        task = asyncio.create_task(worker.call(hold))
        try:
            assert await asyncio.to_thread(entered.wait, 5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            with pytest.raises(Failure) as exc:
                await worker.call(lambda: None)
            assert exc.value.code == "WORKSPACE_BUSY"
        finally:
            release.set()
            await worker.close()

    asyncio.run(exercise())


@pytest.mark.parametrize("path", ["projection", "occurrence"])
def test_map_guards_on_lightweight_install(api, path):
    url = V1 + "workspace/" + path
    payload = dict(collection_revision=0, snapshot_id=PRIVATE, occurrence_id=PRIVATE)
    if path == "projection":
        payload["query"] = PRIVATE
        for bad in (dict(query=" "), dict(query="x" * 4097), dict(include=["x"] * 61)):
            error(api.post(url, json={**payload, **bad}), 422, "INVALID_REQUEST")
    error(api.post(url, json=payload, headers={"Origin": "null"}), 403, "ORIGIN_DENIED")
    error(api.post(url, json={**payload, "save_history": True}), 422, "INVALID_REQUEST")
    error(api.post(url, json=payload), 409, "STALE_MAP")
    assert api.get(V1 + "workspace/status").json()["runtime"]["encoder_initializations"] == 0
