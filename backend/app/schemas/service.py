from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import VERSION


class ServiceInfo(BaseModel):
    model_config = ConfigDict(
        validate_default=True, json_schema_serialization_defaults_required=True
    )

    service: Literal["vectorseek-api"] = "vectorseek-api"
    version: str = Field(default=VERSION, pattern=r"^\d+\.\d+\.\d+$")


class Metadata(ServiceInfo):
    name: str
    docs: str
    health: str


class Health(ServiceInfo):
    status: Literal["healthy"] = "healthy"
