"""
backend/database/__init__.py
=============================
Exposes the most commonly imported database symbols so other modules can
write short imports:

    from backend.database import Base, engine, get_db
    from backend.database import Equipment, Telemetry, Alert, Prediction
"""

from backend.database.database import Base, SessionLocal, engine, get_db
from backend.database.models import Alert, Equipment, Prediction, Telemetry

__all__ = [
    "Base",
    "SessionLocal",
    "engine",
    "get_db",
    "Equipment",
    "Telemetry",
    "Alert",
    "Prediction",
]
