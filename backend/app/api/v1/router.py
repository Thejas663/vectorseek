from fastapi import APIRouter

from app.core.config import API_PREFIX
from app.schemas.service import Health

router = APIRouter(prefix=API_PREFIX)


@router.get("/health", tags=["Service"], summary="Check API liveness")
async def health() -> Health:
    """Confirms this API process can answer requests. No model, index or storage checks."""
    return Health()
