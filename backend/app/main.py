import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import router
from app.core.config import API_PREFIX, VERSION, Settings
from app.schemas.service import Metadata

logger = logging.getLogger("uvicorn.error.vectorseek")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("Starting %s %s", app.title, app.version)
    try:
        if hasattr(app.state, "workspace_settings"):
            from app.api.v1.workspace import Worker

            app.state.worker = Worker(app.state.workspace_settings)
            await app.state.worker.start()
        yield
    finally:
        if hasattr(app.state, "worker"):
            await app.state.worker.close()
            del app.state.worker
        logger.info("Stopping %s", app.title)


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()
    api = FastAPI(
        title="VectorSeek API",
        version=VERSION,
        description="Local search workspace and stateless previews."
        if config.workspace_enabled
        else "Service health and stateless text and file ingestion. Workspace disabled.",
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
        allow_methods=["GET", "POST", "PUT", "DELETE"]
        if config.workspace_enabled
        else ["GET", "POST"],
        allow_headers=["If-Match"] if config.workspace_enabled else [],
        expose_headers=["ETag", "Retry-After"] if config.workspace_enabled else [],
        allow_credentials=False,
    )
    api.include_router(router)
    if config.workspace_enabled:
        from app.api.v1.workspace import router as workspace_router

        api.state.workspace_settings = config
        api.include_router(workspace_router)
    else:

        @api.get(f"{API_PREFIX}/workspace/status", include_in_schema=False)
        async def disabled(response: Response):
            response.headers["Cache-Control"] = "no-store"
            return {"enabled": False}

    @api.get("/", tags=["Service"], summary="Discover the service and its links")
    async def metadata() -> Metadata:
        return Metadata(name=api.title, docs=api.docs_url, health=str(api.url_path_for("health")))

    return api


app = create_app()
