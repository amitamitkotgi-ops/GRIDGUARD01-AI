"""scripts/check_dependencies.py
============================
Verify that all direct dependencies in requirements.txt are installed and consistent.
"""

from __future__ import annotations

import importlib.metadata
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REQ_FILE = PROJECT_ROOT / "requirements.txt"


def _parse_requirements(path: Path) -> list[str]:
    names: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        match = re.match(r"^([A-Za-z0-9_.-]+)", line)
        if match:
            names.append(match.group(1))
    return names


def main() -> int:
    print("=== GRIDGUARD AI — Dependency Check ===")
    if not REQ_FILE.exists():
        print(f"[FAIL] requirements.txt not found at {REQ_FILE}")
        return 1

    failures = 0
    for pkg in _parse_requirements(REQ_FILE):
        try:
            ver = importlib.metadata.version(pkg)
            print(f"[PASS] {pkg:<22} {ver}")
        except importlib.metadata.PackageNotFoundError:
            print(f"[FAIL] {pkg:<22} NOT INSTALLED")
            failures += 1

    pip_check = subprocess.run(
        [sys.executable, "-m", "pip", "check"],
        capture_output=True,
        text=True,
    )
    if pip_check.returncode == 0:
        print("[PASS] pip check              No broken requirements")
    else:
        print(f"[FAIL] pip check              {pip_check.stdout.strip() or pip_check.stderr.strip()}")
        failures += 1

    print(f"Summary: {failures} failure(s)")
    return 1 if failures > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
