@echo off
REM =============================================================================
REM scripts/setup.bat
REM GRIDGUARD AI — First-time environment setup (Windows)
REM =============================================================================
REM Run this script ONCE from the project root:
REM   scripts\setup.bat
REM =============================================================================

echo ============================================================
echo  GRIDGUARD AI — Environment Setup
echo ============================================================

REM Check Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not found. Please install Python 3.10+ and add it to PATH.
    pause
    exit /b 1
)

echo [1/4] Creating virtual environment (.venv)...
python -m venv .venv
if errorlevel 1 (
    echo ERROR: Failed to create virtual environment.
    pause
    exit /b 1
)

echo [2/4] Activating virtual environment...
call .venv\Scripts\activate.bat

echo [3/4] Installing dependencies from requirements.txt...
pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: pip install failed. Check requirements.txt and your internet connection.
    pause
    exit /b 1
)

echo [4/4] Copying .env.example to .env (if .env does not exist)...
if not exist .env (
    copy .env.example .env
    echo   .env created. Edit it with your local settings if needed.
) else (
    echo   .env already exists — skipping copy.
)

echo.
echo ============================================================
echo  Setup complete!
echo  Next steps:
echo    1. Edit .env if you need to change any settings.
echo    2. Run scripts\run_backend.bat to start FastAPI.
echo    3. Run scripts\run_simulator.bat to start the simulator.
echo ============================================================
pause
