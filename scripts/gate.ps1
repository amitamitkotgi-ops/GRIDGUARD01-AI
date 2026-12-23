$ErrorActionPreference = "Stop"
$env:DATABASE_URL="sqlite:///./gate.db"
$python=".venv\Scripts\python.exe"
& $python -m compileall -q backend config scripts simulator tests ai_models
if ($LASTEXITCODE) { throw "compile" }
Get-ChildItem frontend/js/*.js | ForEach-Object { node --check $_.FullName; if ($LASTEXITCODE) { throw "syntax" } }
& $python -m pytest -q
if ($LASTEXITCODE) { throw "pytest" }
& $python -c "import sqlite3; from scripts.storage import check; check(sqlite3.connect('file:gridguard.db?mode=ro',uri=True))"
