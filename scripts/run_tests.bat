@echo off
REM =============================================================================
REM scripts/run_tests.bat
REM GRIDGUARD AI — Run the full test suite (Windows)
REM =============================================================================
REM Run from the project root:
REM   scripts\run_tests.bat
REM =============================================================================

echo ============================================================
echo  GRIDGUARD AI — Running Tests
echo ============================================================

call .venv\Scripts\activate.bat

REM -v  = verbose output
REM --tb=short = compact tracebacks
python -m pytest tests/ -v --tb=short

pause
