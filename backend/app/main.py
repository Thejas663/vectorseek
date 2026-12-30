import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import router
from app.core.config import VERSION, Settings
from app.schemas.service import Metadata

logger = logging.getLogger("uvicorn.error.vectorseek")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("Starting %s %s", app.title, app.version)
    try:
        yield
    finally:
        logger.info("Stopping %s", app.title)


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()
    api = FastAPI(
        title="VectorSeek API",
        version=VERSION,
        description="Service health and stateless text and file ingestion. Search is planned.",
        lifespan=lifespan,
        redoc_url=None,
    )
    # Multipart diagnostics can include private header data.
    logging.getLogger("python_multipart").setLevel(logging.CRITICAL + 1)
    api.state.file_limits = config.file_limits
    api.state.file_slots = asyncio.Semaphore(config.max_concurrent_files)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET", "POST"],
        allow_credentials=False,
    )
    api.include_router(router)

    @api.get("/", tags=["Service"], summary="Discover the service and its links")
    async def metadata() -> Metadata:
        return Metadata(name=api.title, docs=api.docs_url, health=str(api.url_path_for("health")))

    return api


app = create_app()
