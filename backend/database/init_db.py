"""
backend/database/init_db.py
============================
WHAT:  Creates all database tables on first startup and seeds default data.

WHY:   The developer should never need to run a migration manually just to
       start the project.  Calling init_db() once at startup guarantees the
       tables exist.

HOW:   backend/main.py calls init_db() during the FastAPI lifespan startup
       event (implemented in PHASE 3).

       create_all() is safe to call multiple times — it only creates tables
       that do NOT already exist.  It will never drop or alter existing data.

SEED DATA:
       A default "MOTOR_001" equipment row is inserted if no equipment exists
       yet.  This lets the simulator start sending telemetry immediately
       without a manual setup step.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from backend.database.database import Base, SessionLocal, engine
from backend.database.migrations import run_migrations, verify_database_integrity
from backend.database.models import Equipment
from backend.utils.logger import get_logger

logger = get_logger(__name__)


def init_db(target_engine: Engine | None = None) -> None:
    """Run safe migrations, create missing tables, verify integrity, and seed data.

    Raises MigrationError on migration or integrity failure so startup halts
    rather than running against an incompatible schema.
    """
    active_engine = target_engine or engine
    logger.info("Initializing database …")

    # 1. Create any tables that do not yet exist
    Base.metadata.create_all(bind=active_engine)
    logger.info("Database tables ready.")

    # 2. Upgrade legacy tables and create indexes after tables exist
    run_migrations(active_engine)

    # 3. Verify foreign keys, required columns, and migration tracking
    verify_database_integrity(active_engine)

    # 4. Seed default equipment
    _seed_default_equipment(active_engine)


def _seed_default_equipment(active_engine: Engine | None = None) -> None:
    """Insert the default motor equipment row if it does not already exist."""
    db: Session = (
        sessionmaker(autocommit=False, autoflush=False, bind=active_engine)()
        if active_engine is not None
        else SessionLocal()
    )
    try:
        existing = db.query(Equipment).filter_by(equipment_id="MOTOR_001").first()
        if existing is None:
            default_equipment = Equipment(
                equipment_id="MOTOR_001",
                name="DC Motor — GridGuard Prototype",
                device_id="ESP32_001",
                equipment_type="DC_MOTOR",
                rated_voltage=12.0,
                status="active",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
            db.add(default_equipment)
            db.commit()
            logger.info("Seeded default equipment: MOTOR_001")
        else:
            logger.info("Default equipment MOTOR_001 already exists — skipping seed.")
    except Exception as exc:
        db.rollback()
        logger.error("Failed to seed default equipment: %s", type(exc).__name__)
        raise
    finally:
        db.close()
