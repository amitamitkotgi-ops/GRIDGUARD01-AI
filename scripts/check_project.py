"""scripts/check_project.py
=======================
Verify GRIDGUARD AI folders, model artifacts, backend importability, frontend assets, and pytest.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

REQUIRED_DIRS = [
    "ai_models",
    "backend",
    "config",
    "data",
    "docs",
    "firmware",
    "frontend",
    "scripts",
    "simulator",
    "tests",
]

REQUIRED_FILES = [
    "config/thresholds.yaml",
    "ai_models/anomaly_detection/saved_models/isolation_forest.joblib",
    "data/sample/sample_telemetry.csv",
    "frontend/index.html",
    "frontend/js/api.js",
    "frontend/js/websocket.js",
    "firmware/esp32/gridguard_esp32.ino",
]


def main() -> int:
    print("=== GRIDGUARD AI — Project Integrity Check ===")
    failures = 0

    for d in REQUIRED_DIRS:
        p = PROJECT_ROOT / d
        if p.is_dir():
            print(f"[PASS] Directory              {d}/")
        else:
            print(f"[FAIL] Directory              {d}/ missing")
            failures += 1

    for f in REQUIRED_FILES:
        p = PROJECT_ROOT / f
        if p.is_file():
            print(f"[PASS] Artifact/File          {f}")
        else:
            print(f"[FAIL] Artifact/File          {f} missing")
            failures += 1

    try:
        mod = importlib.import_module("backend.main")
        assert hasattr(mod, "app")
        print("[PASS] Backend import         backend.main:app imported")
    except Exception as exc:
        print(f"[FAIL] Backend import         {exc}")
        failures += 1

    try:
        import pytest  # noqa: F401
        print(f"[PASS] Test runner            pytest {pytest.__version__} available")
    except Exception as exc:
        print(f"[FAIL] Test runner            {exc}")
        failures += 1

    print(f"Summary: {failures} failure(s)")
    return 1 if failures > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
