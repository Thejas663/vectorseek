from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import DEFAULT_ORIGINS, VERSION, Settings
from app.main import create_app
from app.schemas.service import Health


@pytest.fixture
def client() -> Iterator[TestClient]:
    config = Settings(cors_origins=DEFAULT_ORIGINS, _env_file=None)
    with TestClient(create_app(config)) as session:
        yield session


def test_discovery(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "name": "VectorSeek API",
        "service": "vectorseek-api",
        "version": VERSION,
        "docs": "/docs",
        "health": "/api/v1/health",
    }


def test_health_contract(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    health = Health.model_validate(response.json())
    assert response.json() == {"service": "vectorseek-api", "version": VERSION, "status": "healthy"}
    assert health.version == VERSION


def test_documentation(client: TestClient) -> None:
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "/openapi.json" in docs.text
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    spec = schema.json()
    assert spec["info"]["version"] == VERSION
    assert set(spec["components"]["schemas"]["Health"]["required"]) == {
        "service",
        "status",
        "version",
    }
    assert "get" in spec["paths"]["/"]
    health = spec["paths"]["/api/v1/health"]["get"]
    assert health["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/Health"
    }


def test_only_documented_operations(client: TestClient) -> None:
    unknown = client.get("/api/v1/search")
    assert unknown.status_code == 404
    assert unknown.json() == {"detail": "Not Found"}
    assert client.post("/api/v1/health").status_code == 405


@pytest.mark.parametrize("origin", [*DEFAULT_ORIGINS, "https://outside.example"])
def test_cors(client: TestClient, origin: str) -> None:
    headers = {"Origin": origin}
    response = client.get("/api/v1/health", headers=headers)
    preflight = client.options(
        "/api/v1/health", headers={**headers, "Access-Control-Request-Method": "GET"}
    )
    allowed = origin in DEFAULT_ORIGINS
    assert preflight.status_code == (200 if allowed else 400)
    for result in [response, preflight]:
        assert result.headers.get("access-control-allow-origin") == (origin if allowed else None)
        assert "access-control-allow-credentials" not in result.headers


def test_configured_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VECTORSEEK_CORS_ORIGINS", '["http://localhost:3200"]')
    with TestClient(create_app(Settings(_env_file=None))) as client:
        response = client.get("/", headers={"Origin": "http://localhost:3200"})
        assert response.headers["access-control-allow-origin"] == "http://localhost:3200"
        assert (
            "access-control-allow-origin"
            not in client.get("/", headers={"Origin": DEFAULT_ORIGINS[0]}).headers
        )


@pytest.mark.parametrize("origins", [(), ("*",), ("https://*.example",), ("https://host/path",)])
def test_invalid_origins_fail_at_startup(origins: tuple[str, ...]) -> None:
    with pytest.raises(ValidationError, match="cors_origins"):
        Settings(cors_origins=origins, _env_file=None)
