"""
backend/main.py
===============
WHAT:  The FastAPI application entry point.

WHY:   This file creates the FastAPI app instance, configures CORS,
       registers all API routers, and calls init_db() at startup so the
       database is always ready before the first request arrives.

HOW:   Uvicorn imports this module and calls the `app` object.
       Run from the project root with:
           python -m uvicorn backend.main:app --reload

ARCHITECTURE OVERVIEW:
    Request comes in
        ↓
    FastAPI middleware (CORS, etc.)
        ↓
    Router (health / telemetry / alerts / equipment / analytics / websocket)
        ↓
    Route function
        ↓
    Service layer (business logic)
        ↓
    Database (SQLAlchemy / SQLite)
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
import asyncio
import os

from fastapi import FastAPI, Depends
from backend.security import install, authorize, validate
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config.settings import settings
from backend.database.init_db import init_db
from backend.utils.logger import get_logger

# Import all routers — each router handles one group of endpoints
from backend.api.routes.health import router as health_router

# These routers are stubs for now — they will be filled in later phases.
# We import them here so main.py does NOT need to change in future phases;
# only the router files themselves will grow.
from backend.api.routes.telemetry import router as telemetry_router
from backend.api.routes.alerts import router as alerts_router
from backend.api.routes.equipment import router as equipment_router
from backend.api.routes.analytics import router as analytics_router
from backend.api.routes.simulator import router as simulator_router
from backend.api.routes.websocket import router as websocket_router

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Lifespan — runs once at startup and once at shutdown
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown logic.

    STARTUP:
        - Log that the application is starting
        - Call init_db() to create tables and seed default data

    SHUTDOWN:
        - Log clean shutdown message
    """
    # ── Startup ───────────────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("  %s — starting up", settings.APP_NAME)
    logger.info("  Predict. Detect. Protect.")
    logger.info("=" * 60)

    validate()
    init_db()  # Creates tables + seeds MOTOR_001 if needed

    from backend.services.simulator_service import simulator_manager
    simulator_manager.set_event_loop(asyncio.get_running_loop())

    if settings.DEMO_AUTO_START and "PYTEST_CURRENT_TEST" not in os.environ:
        try:
            from backend.api.schemas.simulator_schema import SimulatorConfigRequest
            from backend.database.database import SessionLocal
            db = SessionLocal()
            try:
                simulator_manager.start(
                    SimulatorConfigRequest(scenario="NORMAL", equipment_id="MOTOR_001"),
                    db=db,
                )
            finally:
                db.close()
            logger.info("Demo Mode simulator auto-started on startup.")
        except Exception as exc:
            logger.warning("Demo Mode auto-start skipped: %s", exc)

    logger.info("API docs available at: http://%s:%d/docs", "127.0.0.1", settings.API_PORT)
    logger.info("Server ready.")

    try:
        yield
    finally:
        from backend.services.simulator_service import SimulatorControlError
        from backend.api.routes.websocket import manager
        try:
            await asyncio.to_thread(simulator_manager.stop)
        except SimulatorControlError:
            pass
        simulator_manager.set_event_loop(None)
        from backend.security import sessions
        sessions.clear()
        for ws in list(manager.active_connections):
            try:
                await asyncio.wait_for(ws.close(code=1001), 2)
            except Exception:
                logger.warning("Socket already closed")
            manager.disconnect(ws)

    # ── Shutdown ──────────────────────────────────────────────────────────────
    logger.info("%s — shutting down. Goodbye.", settings.APP_NAME)


# ---------------------------------------------------------------------------
# FastAPI application instance
# ---------------------------------------------------------------------------
app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "AI-Powered Industrial Energy Monitoring and Anomaly Detection System.\n\n"
        "**Prototype** — for hackathon demonstration purposes.\n\n"
        "Monitors a 12V DC motor via ESP32 (or simulator) using ACS712 and DS18B20 sensors."
    ),
    version="0.1.0-prototype",
    lifespan=lifespan,
    # Disable the default /docs redirect so we can control routing clearly
    docs_url="/docs",
    redoc_url="/redoc",
)


# ---------------------------------------------------------------------------
# CORS middleware
# ---------------------------------------------------------------------------
# This allows a future frontend (e.g. React on port 3000) to call the API
# from a different origin without being blocked by the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_cors_origins(),   # From CORS_ORIGINS env var
    allow_credentials=True,
    allow_methods=["GET","POST","PUT","PATCH","DELETE"],     # Allow GET, POST, PUT, DELETE, etc.
    allow_headers=["Content-Type","X-API-Key"],     # Allow all headers
)


# ---------------------------------------------------------------------------
# Register routers
# ---------------------------------------------------------------------------
# All REST API routes are mounted under both /api/v1 (versioned industrial API)
# and /api (preserved for backward compatibility with existing clients/tests).
# The WebSocket route is mounted at the root level (/ws/...).

_API_ROUTERS = [
    health_router,
    telemetry_router,
    alerts_router,
    equipment_router,
    analytics_router,
    simulator_router,
]

install(app)
for _router in _API_ROUTERS:
    guards = [] if _router is health_router else [Depends(authorize)]
    app.include_router(_router, dependencies=guards, prefix="/api/v1")
    app.include_router(_router, dependencies=guards, prefix="/api")

app.include_router(websocket_router)   # No /api prefix — WebSocket lives at /ws/telemetry


# ---------------------------------------------------------------------------
# Serve the frontend static files
# ---------------------------------------------------------------------------
# Mount the frontend/ directory at /dashboard so the dashboard is available
# at http://localhost:8000/dashboard/
# This avoids CORS issues when opening HTML files directly from the filesystem.
_FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
if _FRONTEND_DIR.exists():
    app.mount("/dashboard", StaticFiles(directory=str(_FRONTEND_DIR), html=True), name="frontend")
    logger.info("Frontend served at http://%s:%d/dashboard/", "127.0.0.1", settings.API_PORT)


# ---------------------------------------------------------------------------
# Root redirect — friendly message at /
# ---------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
def root():
    """Simple root response so visiting http://localhost:8000/ is not a 404."""
    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "tagline": "Predict. Detect. Protect.",
        "docs": "/docs",
        "health": "/api/health",
        "api_v1": "/api/v1/health",
        "dashboard": "/dashboard/",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.main:app",
        host="127.0.0.1",
        port=settings.API_PORT,
        workers=1,
        ws_max_size=16384,
        timeout_keep_alive=5,
        timeout_graceful_shutdown=20,
        reload=False,
    )
