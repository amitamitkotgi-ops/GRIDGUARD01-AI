"""
backend/utils/logger.py
========================
WHAT:  Centralized logging configuration for GridGuard AI.

WHY:   Using Python's built-in logging module (instead of plain print)
       means we can control log level, format, and output in one place.
       Every module calls get_logger(__name__) to get its own named logger.

HOW:   Import and use like this:
           from backend.utils.logger import get_logger
           logger = get_logger(__name__)
           logger.info("Something happened")
           logger.warning("Something might be wrong")
           logger.error("Something went wrong: %s", error)

       The root logger is configured once when this module is first imported.
       Subsequent calls to get_logger() return child loggers that inherit
       the root configuration automatically.
"""

from __future__ import annotations

import logging
import sys

from config.settings import settings

# ---------------------------------------------------------------------------
# Internal flag — ensures we only configure the root logger once
# ---------------------------------------------------------------------------
_configured = False


def _configure_root_logger() -> None:
    """Set up the root logger with a consistent format.

    Called once on first import of this module.
    """
    global _configured
    if _configured:
        return

    # Convert the string log level from settings to a logging constant.
    # e.g. "INFO" → logging.INFO, "DEBUG" → logging.DEBUG
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)

    # Log format:  2026-01-01 12:00:00,000 | INFO     | backend.main | Message
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Send all log output to stdout so VS Code terminal shows it clearly
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Avoid adding duplicate handlers if something else already added one
    if not root_logger.handlers:
        root_logger.addHandler(handler)

    # Quiet down noisy third-party libraries
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

    import json
    from logging.handlers import RotatingFileHandler

    class EventFormatter(logging.Formatter):
        def format(self, record):
            return json.dumps(dict(time=self.formatTime(record), level=record.levelname,
                                   component=record.name, message=record.getMessage()))

    file = RotatingFileHandler("gridguard.log", maxBytes=2000000, backupCount=5,
                               encoding="utf8", delay=True)
    file.setFormatter(EventFormatter())
    logging.getLogger("backend").addHandler(file)
    _configured = True


def get_logger(name: str) -> logging.Logger:
    """Return a named logger for the given module.

    Args:
        name: Typically pass __name__ so the logger is named after the module.

    Returns:
        A configured logging.Logger instance.

    Example:
        logger = get_logger(__name__)
        logger.info("Server started on port %d", 8000)
    """
    _configure_root_logger()
    return logging.getLogger(name)
