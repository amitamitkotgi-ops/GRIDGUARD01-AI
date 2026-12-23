"""scripts/check_environment.py
===========================
Automated environment check for GRIDGUARD AI (Windows 11 / Python 3.11+).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def _status(label: str, state: str, detail: str) -> None:
    print(f"[{state:<4}] {label:<30} {detail}")


def main() -> int:
    failures = 0
    warnings = 0

    print("=== GRIDGUARD AI — Environment Check ===")

    # 1. Python version
    ver = sys.version_info
    ver_str = f"{ver.major}.{ver.minor}.{ver.micro}"
    if ver.major == 3 and ver.minor == 11:
        _status("Python version", "PASS", f"{ver_str} ({sys.executable})")
    elif ver.major == 3 and ver.minor >= 10:
        _status("Python version", "WARN", f"{ver_str} (3.11.x preferred)")
        warnings += 1
    else:
        _status("Python version", "FAIL", f"{ver_str} (requires Python 3.10+)")
        failures += 1

    # 2. Virtual environment
    in_venv = sys.prefix != sys.base_prefix
    if in_venv:
        _status("Virtual environment", "PASS", f"Active ({sys.prefix})")
    else:
        _status("Virtual environment", "WARN", "Not running inside .venv")
        warnings += 1

    # 3. Disk space
    try:
        usage = shutil.disk_usage(PROJECT_ROOT)
        free_gb = usage.free / (1024 ** 3)
        if free_gb > 1.0:
            _status("Disk space", "PASS", f"{free_gb:.2f} GB free")
        elif free_gb > 0:
            _status("Disk space", "WARN", f"Low disk space: {free_gb:.2f} GB free")
            warnings += 1
        else:
            _status("Disk space", "WARN", "Reported 0.00 GB free (may be sandboxed)")
            warnings += 1
    except Exception as exc:
        _status("Disk space", "WARN", f"Unable to query: {exc}")
        warnings += 1

    # 4. Environment configuration (.env / .env.example / config.settings)
    env_file = PROJECT_ROOT / ".env"
    env_example = PROJECT_ROOT / ".env.example"
    if env_file.exists():
        _status(".env file", "PASS", str(env_file))
    elif env_example.exists():
        _status(".env file", "WARN", ".env missing; using defaults / .env.example available")
        warnings += 1
    else:
        _status(".env file", "FAIL", "Neither .env nor .env.example found")
        failures += 1

    try:
        from config.settings import settings
        _status("Settings validation", "PASS", f"APP_NAME={settings.APP_NAME!r}, PORT={settings.API_PORT}")
    except Exception as exc:
        _status("Settings validation", "FAIL", str(exc))
        failures += 1

    # 5. Git status
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0:
            _status("Git repository", "PASS", "Initialized")
        else:
            _status("Git repository", "WARN", "Not initialized (.git missing)")
            warnings += 1
    except FileNotFoundError:
        _status("Git repository", "WARN", "git executable not found on PATH")
        warnings += 1

    print(f"Summary: {failures} failure(s), {warnings} warning(s)")
    return 1 if failures > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
