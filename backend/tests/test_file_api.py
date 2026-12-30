"""Browser contract, multipart transport, cleanup and concurrency."""

import asyncio
import json
import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Event

import pypdf
import pytest
import starlette.formparsers as forms
from fastapi.testclient import TestClient
from starlette.types import Message

from app.core.config import DEFAULT_ORIGINS, Settings
from app.ingestion import ProcessingConfig
from app.ingestion.files import FileLimits, SourceFile, ingest_file
from app.main import create_app
from examples.file_samples import CALL, DRILL, NOTE, coaching_pdf

URL = "/api/v1/ingestion/preview-file"
TXT = ("private.txt", NOTE.encode(), "text/plain")


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(Settings(_env_file=None))) as session:
        yield session


def test_generated_drill_acceptance(client: TestClient) -> None:
    data = coaching_pdf()
    response = client.post(URL, files={"file": ("Running drill.pdf", data, "application/pdf")})
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    result = response.json()
    assert result["file_revision"] == sha256(data).hexdigest()
    assert result["page_count"] == 3 and result["pages_with_text"] == 2
    assert result["passage_count"] == 2
    (warning,) = result["warnings"]
    assert (warning["code"], warning["page_number"]) == ("NO_EXTRACTABLE_TEXT_ON_PAGE", 2)
    assert [p["page_number"] for p in result["pages"]] == [1, 2, 3]
    diagram = result["pages"][1]
    assert diagram["status"] == "no_text" and diagram["passages"] == []
    ids = set()
    for number, start in [(1, 41), (3, 52)]:
        page = result["pages"][number - 1]
        source = page["extracted_text"]
        assert source == "\n".join(DRILL[number - 1])
        assert source[start : start + len(CALL)] == CALL
        (passage,) = page["passages"]
        assert passage["page_number"] == number
        assert passage["file_id"] == page["file_id"] == result["file_id"]
        assert passage["file_revision"] == result["file_revision"]
        assert passage["source_start"] <= start < start + len(CALL) <= passage["source_end"]
        assert passage["text"] == source[passage["source_start"] : passage["source_end"]]
        ids.add(passage["passage_id"])
    assert len(ids) == 2


def test_optional_fields_and_swagger_defaults(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()["paths"][URL]["post"]
    form = spec["requestBody"]["content"]["multipart/form-data"]["schema"]
    assert form["required"] == ["file"] and form["properties"]["file"]["format"] == "binary"
    assert set(spec["responses"]) == {"200", "400", "413", "415", "422", "503"}
    fields = form["properties"]
    defaults = {
        key: field.get("example", field.get("default"))
        for key, field in fields.items()
        if key != "file"
    }
    files = {"file": TXT}
    assert (
        client.post(URL, files=files, data=defaults).json() == client.post(URL, files=files).json()
    )
    metadata = {"title": "Running", "source_id": "practice"}
    config = {"max_chunk_chars": 18, "overlap_chars": 4}
    response = client.post(URL, files=files, data=metadata | config)
    source = SourceFile(filename=TXT[0], data=TXT[1], **metadata)
    assert response.json() == ingest_file(source, ProcessingConfig(**config)).model_dump(
        mode="json"
    )


@pytest.mark.parametrize(
    ("upload", "fields", "status", "code"),
    [
        (("private.exe", b"secret", "application/octet-stream"), {}, 415, "UNSUPPORTED_FILE_TYPE"),
        (("private.pdf", b"secret", "application/pdf"), {}, 415, "UNSUPPORTED_FILE_TYPE"),
        (("private.txt", b"secret", "application/pdf"), {}, 415, "UNSUPPORTED_FILE_TYPE"),
        (("../private.txt", b"secret"), {}, 422, "INVALID_FILENAME"),
        (("private.pdf", b"%PDF-secret\n%%EOF"), {}, 422, "INVALID_PDF"),
        (("private.txt", b"secret\xff"), {}, 422, "INVALID_TEXT_ENCODING"),
        (("private.txt", b""), {}, 422, "EMPTY_FILE"),
        (("private.pdf", coaching_pdf((None,))), {}, 422, "NO_EXTRACTABLE_TEXT"),
        (("private.md", b"x" * 100_001), {}, 422, "EXTRACTED_TEXT_LIMIT_EXCEEDED"),
        (
            ("private.txt", b"x" * 1025),
            {"max_chunk_chars": "1", "overlap_chars": "0"},
            422,
            "PASSAGE_LIMIT_EXCEEDED",
        ),
        (
            ("private.txt", b"x\n\n" * 100),
            {"max_chunk_chars": "8", "overlap_chars": "4"},
            422,
            "EXPANSION_LIMIT_EXCEEDED",
        ),
        (TXT, {"title": "secret\nline"}, 422, "INVALID_METADATA"),
        (TXT, {"source_id": " "}, 422, "INVALID_METADATA"),
        (TXT, {"source_id": "x" * 129}, 422, "INVALID_METADATA"),
        (TXT, {"max_chunk_chars": "1.0"}, 422, "INVALID_CONFIG"),
        (TXT, {"max_chunk_chars": "40"}, 422, "INVALID_CONFIG"),
        (TXT, {"overlap_chars": "-1"}, 422, "INVALID_CONFIG"),
        (TXT, {"overlap_chars": "301"}, 422, "INVALID_CONFIG"),
        (TXT, {"secret": "private"}, 400, "INVALID_MULTIPART"),
        (TXT, {"title": "x" * 1025}, 400, "INVALID_MULTIPART"),
    ],
)
def test_private_failures(
    client: TestClient,
    upload: tuple,
    fields: dict,
    status: int,
    code: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    response = client.post(URL, files={"file": upload}, data=fields)
    assert response.status_code == status and response.json()["code"] == code
    assert set(response.json()) == {"code", "message"}
    assert all(
        x not in response.text + caplog.text for x in ["private", "secret", NOTE, "Traceback"]
    )
    assert client.get("/api/v1/health").status_code == 200


def test_multipart_structure_and_missing_file(client: TestClient) -> None:
    assert client.post(URL, json={}).status_code == 415
    missing = client.post(URL, files={"title": (None, "title")})
    assert missing.status_code == 400 and missing.json()["code"] == "MISSING_FILE"
    for fields in [
        [("file", TXT), ("file", TXT)],
        [("file", TXT), ("title", (None, "A")), ("title", (None, "B"))],
    ]:
        assert client.post(URL, files=fields).status_code == 400
    headers = {"Content-Type": "multipart/form-data; boundary=q"}
    for content in [
        b"secret",
        b"--q\r\n\r\nsecret\r\n--q--",
        b'--q\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n\r\nsecret',
    ]:
        response = client.post(URL, content=content, headers=headers)
        assert response.status_code == 400 and response.json()["code"] == "INVALID_MULTIPART"
    empty = b'--q\r\nContent-Disposition: form-data; name="file"; filename=""\r\n\r\nhi\r\n--q--'
    assert client.post(URL, content=empty, headers=headers).json()["code"] == "INVALID_FILENAME"


def test_spools_closed_on_success_and_failures(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened = []
    original = forms.SpooledTemporaryFile

    def track(**kwargs):
        spool = original(**kwargs)
        opened.append(spool)
        return spool

    monkeypatch.setattr(forms, "SpooledTemporaryFile", track)
    monkeypatch.setattr(forms.MultiPartParser, "spool_max_size", 1)
    for data, status in [(NOTE.encode(), 200), (b"\xffsecret", 422)]:
        assert client.post(URL, files={"file": ("note.txt", data)}).status_code == status
    partial = b'--x\r\nContent-Disposition: form-data; name="file"; filename="x.txt"\r\n\r\nsecret'
    assert (
        client.post(
            URL, content=partial, headers={"Content-Type": "multipart/form-data; boundary=x"}
        ).status_code
        == 400
    )
    assert len(opened) == 3 and all(s.closed for s in opened)


def test_distinct_file_and_json_caps(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VECTORSEEK_FILE_LIMITS", '{"max_file_bytes":48,"max_response_bytes":20}')
    with TestClient(create_app(Settings(_env_file=None))) as session:
        small = session.post(URL, files={"file": TXT})
        assert small.status_code == 422 and small.json()["code"] == "RESPONSE_LIMIT_EXCEEDED"
        large = session.post(URL, files={"file": ("x.txt", b"x" * 49)})
        assert large.status_code == 413 and large.json()["code"] == "FILE_TOO_LARGE"


@pytest.mark.parametrize("declared", [None, 1, FileLimits().max_request_bytes + 1])
def test_body_ceiling_before_parsing_remainder(declared: int | None) -> None:
    headers = [(b"content-type", b"multipart/form-data; boundary=z")]
    if declared is not None:
        headers.append((b"content-length", str(declared).encode()))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": URL,
        "query_string": b"",
        "headers": headers,
        "server": ("test", 80),
        "client": ("client", 123),
    }
    sent: list[Message] = []
    chunks = [
        b'--z\r\nContent-Disposition: form-data; name="file"; filename="x.txt"\r\n\r\n',
        b"x" * FileLimits().max_request_bytes,
    ]

    async def receive() -> Message:
        assert chunks, "read past the body limit"
        return {"type": "http.request", "body": chunks.pop(0), "more_body": True}

    async def send(message: Message) -> None:
        sent.append(message)

    asyncio.run(create_app(Settings(_env_file=None))(scope, receive, send))
    assert sent[0]["status"] == 413 and json.loads(sent[1]["body"])["code"] == "REQUEST_TOO_LARGE"
    assert len(chunks) == (2 if declared and declared > FileLimits().max_request_bytes else 0)


def test_parser_failure_discards_prior_pages_and_logs_no_text(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    original = pypdf.PageObject.extract_text
    calls = []

    def fail_second(page, **kwargs):
        calls.append(page)
        if len(calls) == 2:
            logging.getLogger("pypdf.test").warning("secret")
            raise RuntimeError("secret")
        return original(page, **kwargs)

    monkeypatch.setattr(pypdf.PageObject, "extract_text", fail_second)
    response = client.post(URL, files={"file": ("f.pdf", coaching_pdf())})
    assert response.status_code == 422 and response.json()["code"] == "INVALID_PDF"
    assert (
        len(calls) == 2
        and "secret" not in response.text + caplog.text
        and CALL not in response.text
    )


def test_worker_keeps_health_responsive_and_rejects_excess_work(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    running, release = Event(), Event()
    original = pypdf.PageObject.extract_text

    def hold(page, **kwargs):
        running.set()
        assert release.wait(5)
        return original(page, **kwargs)

    monkeypatch.setattr(pypdf.PageObject, "extract_text", hold)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, URL, files={"file": ("f.pdf", coaching_pdf())})
        try:
            assert running.wait(5)
            assert client.get("/api/v1/health").status_code == 200
            busy = client.post(URL, files={"file": TXT})
            assert busy.status_code == 503 and busy.json()["code"] == "EXTRACTION_BUSY"
        finally:
            release.set()
        assert future.result().status_code == 200
    assert client.post(URL, files={"file": TXT}).status_code == 200


def test_file_cors(client: TestClient) -> None:
    for origin, allowed in [(DEFAULT_ORIGINS[0], True), ("https://outside.example", False)]:
        headers = {"Origin": origin}
        preflight = client.options(
            URL,
            headers=headers
            | {
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert preflight.status_code == (200 if allowed else 400)
        response = client.post(URL, headers=headers, files={"file": TXT})
        assert response.headers.get("access-control-allow-origin") == (origin if allowed else None)
