"""
backend/api/routes/health.py
=============================
WHAT:  Provides the GET /api/health endpoint.

WHY:   A health endpoint is the simplest way to verify the backend is running.
       It also reports the database status so you know both the API AND the
       database are working correctly.

HOW:   The route is registered in main.py under the /api prefix.
       It is the first endpoint to test after starting the server.

USAGE:
    curl http://localhost:8000/api/health
    # or open http://localhost:8000/api/health in your browser
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import text

from backend.database.database import get_db
from backend.utils.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
# All routes defined here are registered with prefix="/api" in main.py,
# so the full path becomes GET /api/health.
router = APIRouter(tags=["Health"])


# ---------------------------------------------------------------------------
# Response schema
# ---------------------------------------------------------------------------
class HealthResponse(BaseModel):
    """Shape of the JSON body returned by GET /api/health."""

    status: str           # "ok" when everything is running
    app_name: str         # Application name from settings
    version: str          # Hardcoded prototype version string
    timestamp: str        # Current UTC time (ISO 8601)
    database: str         # "connected" or "error"


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------
@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    description="Returns the operational status of the API and database.",
)
def get_health(db: Session = Depends(get_db)) -> HealthResponse:
    """Check that FastAPI and the SQLite database are both working.

    Args:
        db: SQLAlchemy session injected by FastAPI via Depends(get_db).

    Returns:
        HealthResponse with status "ok" and database "connected" on success.
    """
    from config.settings import settings

    # Try a minimal database query to confirm the connection is live
    database_status = "connected"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("Health check — database error: %s", exc)
        database_status = "error"

    return HealthResponse(
        status="ok" if database_status == "connected" else "degraded",
        app_name=settings.APP_NAME,
        version="0.1.0-prototype",
        timestamp=datetime.now(timezone.utc).isoformat(),
        database=database_status,
    )
