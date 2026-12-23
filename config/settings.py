"""
config/settings.py
==================
WHAT:  Central application configuration loaded from environment variables
       (or a .env file via python-dotenv).
WHY:   Keeps all tuneable values in one place so nothing is hard-coded inside
       route or service files.
HOW:   Any module that needs a setting imports `settings` from here.
       Example:
           from config.settings import settings
           print(settings.APP_NAME)
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All application settings with sensible defaults.

    Values can be overridden by a .env file in the project root or by real
    environment variables — whichever is present at runtime.
    """

    # ── Application ───────────────────────────────────────────────────────────
    APP_NAME: str = "GridGuard AI"
    LOG_LEVEL: str = "INFO"

    # ── API server ────────────────────────────────────────────────────────────
    API_HOST: str = "127.0.0.1"
    PRODUCTION: bool = False
    OPERATOR_KEY: str = Field(default="", repr=False)
    DEVICE_KEY: str = Field(default="", repr=False)
    API_PORT: int = Field(default=8000, ge=1, le=65535)

    # ── Database ──────────────────────────────────────────────────────────────
    # SQLite path relative to the project root.
    DATABASE_URL: str = "sqlite:///./gridguard.db"

    # ── CORS ──────────────────────────────────────────────────────────────────
    # Comma-separated list of allowed frontend origins.
    # "null" allows file:// origin for direct HTML development without a server.
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000,http://localhost:8080"

    # ── Simulator ─────────────────────────────────────────────────────────────
    SIMULATOR_API_URL: str = "http://localhost:8000"

    # ── Sensor Data Quality Engine ────────────────────────────────────────────
    # Stale / future timestamp thresholds (seconds)
    TELEMETRY_STALE_MAX_AGE_SECONDS: float = 60.0
    TELEMETRY_FUTURE_TOLERANCE_SECONDS: float = 30.0
    # Power consistency check: |power_w - V*I| <= max(abs_w, rel * V*I)
    POWER_TOLERANCE_ABS_W: float = 1.0
    POWER_TOLERANCE_REL: float = 0.10

    # ── WebSocket ─────────────────────────────────────────────────────────────
    WS_HEARTBEAT_INTERVAL_SECONDS: float = 25.0
    WS_INACTIVE_TIMEOUT_SECONDS: float = 90.0
    WS_TELEMETRY_STALE_SECONDS: float = 20.0

    # ── Demo Mode ─────────────────────────────────────────────────────────────
    DEMO_AUTO_START: bool = True

    # ── Pydantic-settings configuration ───────────────────────────────────────
    model_config = SettingsConfigDict(
        env_file=".env",          # load from .env if it exists
        env_file_encoding="utf-8",
        case_sensitive=False,     # DATABASE_URL and database_url both work
        hide_input_in_errors=True,
        extra="ignore",           # silently ignore unknown env vars
    )

    def get_cors_origins(self) -> list[str]:
        """Return CORS_ORIGINS as a Python list, trimming whitespace."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip() not in ("", "null", "*")]


# Single shared instance — import this everywhere.
settings = Settings()
