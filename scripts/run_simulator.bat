@echo off
REM =============================================================================
REM scripts/run_simulator.bat
REM GRIDGUARD AI — Start the telemetry simulator (Windows)
REM =============================================================================
REM Run from the project root (backend must already be running):
REM   scripts\run_simulator.bat
REM =============================================================================

echo ============================================================
echo  GRIDGUARD AI — Starting Telemetry Simulator
echo ============================================================
echo  Make sure the FastAPI backend is running first!
echo  Default target: http://localhost:8000/api/telemetry
echo ============================================================

call .venv\Scripts\activate.bat

python -m simulator.sensor_simulator

pause
