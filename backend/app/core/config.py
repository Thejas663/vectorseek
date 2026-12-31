from pathlib import Path

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.ingestion.files import FileLimits

VERSION = "0.1.0"
API_PREFIX = "/api/v1"
DEFAULT_ORIGINS = ("http://127.0.0.1:3000", "http://localhost:3000")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VECTORSEEK_",
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        frozen=True,
    )

    file_limits: FileLimits = FileLimits()
    workspace_enabled: bool = False
    workspace_db: Path = Path(__file__).resolve().parents[2] / "data" / "workspace.sqlite3"
    max_concurrent_files: int = Field(default=1, ge=1, le=2)
    cors_origins: tuple[str, ...] = Field(default=DEFAULT_ORIGINS, min_length=1)

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        for origin in origins:
            url = AnyHttpUrl(origin)
            if (
                "*" in origin
                or url.username is not None
                or url.password is not None
                or url.path != "/"
                or str(url) != f"{origin}/"
            ):
                raise ValueError("Use exact HTTP(S) origins, e.g. http://127.0.0.1:3000")
        return origins
