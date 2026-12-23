@echo off
REM =============================================================================
REM scripts/run_backend.bat
REM GRIDGUARD AI — Start the FastAPI backend server (Windows)
REM =============================================================================
REM Run from the project root:
REM   scripts\run_backend.bat
REM =============================================================================

echo ============================================================
echo  GRIDGUARD AI — Starting FastAPI Backend
echo ============================================================

REM Activate virtual environment
call .venv\Scripts\activate.bat

REM backend.main reads API_HOST and API_PORT from .env before starting Uvicorn.
REM Loopback only, no reload.
echo Starting server on loopback using API_PORT
echo API docs URL is shown in the startup log.
echo Press CTRL+C to stop.
echo.

python -m backend.main

pause
