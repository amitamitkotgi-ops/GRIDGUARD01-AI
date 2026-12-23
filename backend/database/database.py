"""
backend/database/database.py
============================
WHAT:  Creates the SQLAlchemy engine, session factory, and a FastAPI
       dependency function for getting a database session.

WHY:   Every route that needs the database calls `get_db()` as a
       FastAPI dependency.  SQLAlchemy handles connection pooling.
       SQLite is used so there is no separate database server to install.

HOW:   Other modules import:
           from backend.database.database import engine, SessionLocal, Base, get_db

       Routes use:
           from fastapi import Depends
           from backend.database.database import get_db
           from sqlalchemy.orm import Session

           @router.get("/example")
           def example(db: Session = Depends(get_db)):
               ...
"""

from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from config.settings import settings

# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
# connect_args={"check_same_thread": False} is required for SQLite only.
# It lets FastAPI (which runs requests on different threads) share the same
# SQLite connection safely.
engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False},  # SQLite-specific
    echo=False,   # Set to True temporarily if you want to see raw SQL queries
)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    """Enable SQLite foreign keys and WAL mode on every connection."""
    module_name = type(dbapi_connection).__module__
    if "sqlite3" not in module_name:
        return
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
    finally:
        cursor.close()

# ---------------------------------------------------------------------------
# Session factory
# ---------------------------------------------------------------------------
# autocommit=False  → we control when changes are committed
# autoflush=False   → we control when pending changes are sent to the DB
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# ---------------------------------------------------------------------------
# Declarative base
# ---------------------------------------------------------------------------
# All ORM model classes inherit from Base.
# SQLAlchemy uses Base.metadata to know which tables to create.
class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------------
# FastAPI dependency
# ---------------------------------------------------------------------------
def get_db():
    """Yield a database session for use in a single request.

    This is a FastAPI dependency — use it with Depends(get_db).
    The session is automatically closed after the request finishes,
    even if an error occurs (the finally block guarantees that).

    Example usage in a route:
        @router.get("/something")
        def read_something(db: Session = Depends(get_db)):
            return db.query(SomeModel).all()
    """
    db = SessionLocal()
    try:
        yield db       # FastAPI injects this as the 'db' parameter
    finally:
        db.close()     # Always close the session when the request ends
