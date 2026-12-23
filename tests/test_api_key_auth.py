"""
tests/test_api_key_auth.py
==========================
Tests for Demo Mode automatic startup configuration.
"""

from __future__ import annotations

from config.settings import Settings


class TestDemoAutoStartConfig:
    def test_demo_auto_start_enabled_by_default(self):
        s = Settings(_env_file=None)
        assert s.DEMO_AUTO_START is True
