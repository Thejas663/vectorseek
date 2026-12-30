import asyncio
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from starlette.types import Message

from app.api.v1.ingestion import MAX_REQUEST_BYTES
from app.core.config import DEFAULT_ORIGINS, Settings
from app.ingestion import ProcessingConfig, SourceDocument, ingest
from app.main import create_app

URL = "/api/v1/ingestion/preview"
ORIGIN = DEFAULT_ORIGINS[0]


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(Settings(cors_origins=DEFAULT_ORIGINS, _env_file=None))) as session:
        yield session


def test_preview_returns_actual_passages_and_has_no_session_state(client: TestClient) -> None:
    source = SourceDocument(
        source_id="notes",
        title="Batting",
        text="  🏏   Strike\r\n\r\nTarget the gap.  ",
        source_ref="training",
        page_number=3,
    )
    config = ProcessingConfig(max_chunk_chars=16, overlap_chars=3)
    payload = source.model_dump() | {"config": {"max_chunk_chars": 16, "overlap_chars": 3}}
    expected = ingest(source, config)
    assert expected.passage_count > 1
    for _ in range(2):
        response = client.post(URL, json=payload, headers={"Origin": ORIGIN})
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == ORIGIN
        assert response.json() == expected.model_dump(mode="json")
        assert response.json()["passages"][0]["source_start"] == 2
    assert client.get(URL).status_code == 405


def test_openapi_examples_round_trip(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    route = spec["paths"][URL]["post"]
    assert set(route["responses"]) == {"200", "400", "413", "415", "422"}
    sample = spec["components"]["schemas"]["PreviewRequest"]["examples"][0]
    schema = route["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema["$ref"].endswith("/IngestionResult")
    assert client.post(URL, json=sample).json() == schema["example"]


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"text": "secret"}, "title"),
        ({"title": "secret"}, "text"),
        ({"title": "secret", "text": 123}, "text"),
        ({"title": "secret", "text": ""}, "text"),
        ({"title": "secret", "text": " \t\r\n"}, "text"),
        ({"title": "T", "text": "secret\x01"}, "text"),
        ({"title": "T", "text": "secret", "config": {"max_chunk_chars": "600"}}, "config"),
        ({"title": "T", "text": "secret", "config": {"overlap_chars": 500}}, "config"),
        ({"title": "T", "text": "secret", "secret": True}, "body"),
    ],
)
def test_redacted_validation_failure(client: TestClient, data: dict, field: str) -> None:
    response = client.post(URL, json=data)
    assert response.status_code == 422
    assert field in response.json()["detail"]
    assert "secret" not in response.text
    assert set(response.json()) == {"detail"}


def test_content_type_and_malformed_body(client: TestClient) -> None:
    for headers in [{}, {"content-type": "text/plain"}, {"content-type": "multipart/form-data"}]:
        response = client.post(URL, content=b"secret", headers=headers)
        assert response.status_code == 415
        assert "secret" not in response.text
    for invalid in [b'{"text":"secret"', b'{"text":"\xffsecret"}']:
        response = client.post(URL, content=invalid, headers={"Content-Type": "application/json"})
        assert response.status_code == 400
        assert "secret" not in response.text


def test_text_and_expansion_limits_are_distinct_from_transport_limit(client: TestClient) -> None:
    oversized = client.post(URL, json={"title": "T", "text": "secret" * 100_000})
    assert oversized.status_code == 413
    assert "secret" not in oversized.text
    for text, size, overlap, reason in [
        ("secret" * 20_000, 600, 100, "text"),
        ("secret" * 300, 1, 0, "passage_limit"),
        ("x\n\n" * 100, 8, 4, "expansion_limit"),
    ]:
        payload = {
            "title": "T",
            "text": text,
            "config": {"max_chunk_chars": size, "overlap_chars": overlap},
        }
        response = client.post(URL, json=payload)
        assert response.status_code == 422
        assert reason in response.json()["detail"]
        assert "secret" not in response.text
    assert client.get("/api/v1/health").json()["status"] == "healthy"


@pytest.mark.parametrize("length", [None, 1, MAX_REQUEST_BYTES + 1])
def test_stream_stops_before_parsing_or_reading_the_remainder(length: int | None) -> None:
    # Drive ASGI directly so the test transport cannot combine chunks or fix Content-Length.
    headers = [(b"content-type", b"application/json")]
    if length is not None:
        headers.append((b"content-length", str(length).encode()))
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
        "client": ("client", 1234),
    }
    sent: list[Message] = []
    chunks = [b" " * MAX_REQUEST_BYTES, b"!"]

    async def receive() -> Message:
        assert chunks, "read past the body limit"
        return {"type": "http.request", "body": chunks.pop(0), "more_body": True}

    async def send(message: Message) -> None:
        sent.append(message)

    asyncio.run(create_app()(scope, receive, send))
    assert sent[0]["status"] == 413
    assert len(chunks) == (2 if length and length > MAX_REQUEST_BYTES else 0)


def test_json_preflight_is_origin_and_method_restricted(client: TestClient) -> None:
    headers = {
        "Origin": ORIGIN,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }
    allowed = client.options(URL, headers=headers)
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == ORIGIN
    assert "content-type" in allowed.headers["access-control-allow-headers"].lower()
    assert "POST" in allowed.headers["access-control-allow-methods"]
    forbidden = {"Origin": "https://outside.example"}
    assert client.options(URL, headers=headers | forbidden).status_code == 400
    assert (
        client.options(
            URL, headers=headers | {"Access-Control-Request-Method": "DELETE"}
        ).status_code
        == 400
    )
    actual = client.post(URL, json={"title": "T", "text": "x"}, headers=forbidden)
    assert actual.status_code == 200
    assert "access-control-allow-origin" not in actual.headers
